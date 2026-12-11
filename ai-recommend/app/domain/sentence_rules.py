"""이유 문장 재료 고르기 · 출력 검사 · 입력 지문 규칙(UFR-CRSE-030a · 030b). LLM 없이 시험 가능한 순수 함수."""
import hashlib
import json
import re

from app.domain.entities import CourseCandidate, SentenceCheckResult, SentenceMaterial
from app.domain.enums import Season, TemplateReason, WeatherBand

MAX_LENGTH = 40  # 카드 한 줄 글자 수 상한(공백 포함, UFR-CRSE-030a)

# 밤 재시도 대상: 일시 장애 · 비용 한도처럼 시간이 지나면 풀리는 사유만(검사 탈락 · 근거 없음은 지문이 바뀔 때 다시 만듦)
NIGHTLY_RETRY_REASONS: frozenset[TemplateReason] = frozenset(
    {TemplateReason.GENERATION_FAILED, TemplateReason.CIRCUIT_OPEN, TemplateReason.COST_LIMIT})

# 단계별 앞세울 수치 낱말 순서(UFR-CRSE-030b). 단계 숫자 · 이름 대신 낱말 순서만 바꿔 체력 정보를 보내지 않음
_EMPHASIS_BY_STAGE: dict[int, list[str]] = {
    1: ["쉼터 간격", "짧은 거리", "걷는 시간"],
    2: ["쉼터 간격", "걷는 시간", "짧은 거리"],
    3: ["걷는 거리", "쉼터 수", "걷는 시간"],
}

# 아라비아 숫자(소수 포함). 소수점 앞뒤가 숫자일 때만 한 수로 봄
_ARABIC = re.compile(r"\d+(?:\.\d+)?")
# 글자로 쓴 수: 고유어 · 한자어 수 + 단위, 또는 '반나절'처럼 수를 품은 낱말(UFR-CRSE-030a "세 곳", "삼십 분", "반나절")
_NATIVE_NUMERAL = re.compile(
    r"(?<![가-힣])(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|스무|스물|서른|마흔|쉰)\s?"
    r"(?:곳|개|군데|번|시간|분|바퀴|층|걸음|킬로|km|코스|구간)")
# 한자어 수: 두 글자 이상(삼십 · 십오)이면 바로 단위, 한 글자(삼 · 오)면 띄어 쓴 단위만 봄('구분' · '이분' 오탐 방지)
_SINO_NUMERAL = re.compile(r"(?<![가-힣])(?:[일이삼사오육칠팔구십백천]{2,}\s?|[일이삼사오육칠팔구십백천]\s)"
                           r"(?:분|시간|곳|개|킬로|km|미터|번|층|군데)")
_NUMERAL_WORDS = re.compile(r"반나절|한나절|하루|이틀|사흘|나흘|절반")
# 문장 끝 기호. 숫자 사이 점(3.2km)은 문장 끝으로 보지 않음
_SENTENCE_END = re.compile(r"(?<!\d)[.!?](?!\d)|\n")


def select_material(course: CourseCandidate, weather_band: WeatherBand, season: Season,
                    stage: int) -> SentenceMaterial:
    """허용 목록 항목만 담은 문장 재료를 만듦.

    방법: 코스 수치 · 쉼터 수 · 간격 · 확인 날짜 · 날씨 구간 · 계절만 옮기고, stage는 앞세울 낱말 순서에만 씀.
    값이 없는 수치의 낱말은 앞세울 목록에서 뺌.
    예외: stage가 1 ~ 3이 아니면 ValueError를 발생시킴.
    """
    if stage not in _EMPHASIS_BY_STAGE:
        raise ValueError(f"추천 기준 단계는 1 ~ 3이어야 함: {stage}")
    available = {
        "쉼터 간격": course.average_shelter_interval_minutes is not None,
        "짧은 거리": course.distance_km is not None,
        "걷는 거리": course.distance_km is not None,
        "걷는 시간": course.standard_walk_minutes is not None,
        "쉼터 수": True,
    }
    emphasis = [word for word in _EMPHASIS_BY_STAGE[stage] if available[word]]
    return SentenceMaterial(
        distance_km=course.distance_km,
        standard_walk_minutes=course.standard_walk_minutes,
        shelter_count=course.shelter_count,
        average_shelter_interval_minutes=course.average_shelter_interval_minutes,
        last_checked_date=course.last_checked_date,
        weather_band=weather_band,
        season=season,
        emphasis=emphasis,
    )


def _compact(text: str) -> str:
    return "".join(text.split())


def _check_length(sentence: str) -> bool:
    """40자 이내 한 문장인지 확인함. 끝 문장부호 뒤에 다른 문장이 이어지면 탈락."""
    text = sentence.strip()
    if not text or len(text) > MAX_LENGTH:
        return False
    body = text.rstrip(".!?~ ")
    return _SENTENCE_END.search(body) is None


def _check_numbers(sentence: str, material: SentenceMaterial) -> bool:
    """문장 속 아라비아 숫자가 모두 재료 수치이고, 글자로 쓴 수가 없는지 확인함."""
    if _NATIVE_NUMERAL.search(sentence) or _SINO_NUMERAL.search(sentence) or _NUMERAL_WORDS.search(sentence):
        return False
    allowed = material.numbers()
    return all(number in allowed for number in _ARABIC.findall(sentence))


def _check_forbidden(sentence: str, forbidden_words: list[str]) -> bool:
    """금칙어(사람 가리키기 · 건강 약속 · 진단 · 처방)가 띄어쓰기와 무관하게 없는지 확인함."""
    compact = _compact(sentence)
    return not any(_compact(word) and _compact(word) in compact for word in forbidden_words)


def _check_facility_names(sentence: str, facility_names: list[str], generic_facility_words: list[str]) -> bool:
    """일반 시설어로 끝나는 낱말에 앞말이 붙어 있으면(고유 이름 꼴) 그 코스 시설 이름 · 일반어 목록 안인지 확인함.

    예시: "쉼터가 4곳" → 앞말 없음(통과), "솔숲쉼터에서" → '솔숲쉼터'가 코스 시설 목록에 있어야 통과.
    """
    generic = sorted({word for word in generic_facility_words if word}, key=len, reverse=True)
    if not generic:
        return True
    allowed = {_compact(name) for name in [*facility_names, *generic_facility_words] if name}
    pattern = re.compile(r"([가-힣A-Za-z0-9]+?)(" + "|".join(re.escape(word) for word in generic) + r")")
    for word in re.findall(r"[가-힣A-Za-z0-9]+", sentence):
        # 낱말 맨 앞부터 '앞말 + 일반 시설어'로 시작할 때만 고유 이름 꼴로 봄. 뒤에 붙은 조사는 비교에서 뺌
        match = pattern.match(word)
        if match is not None and match.group(1) + match.group(2) not in allowed:
            return False
    return True


def check_sentence(sentence: str, material: SentenceMaterial, facility_names: list[str],
                   forbidden_words: list[str], generic_facility_words: list[str]) -> SentenceCheckResult:
    """출력 검사 4종을 정해진 순서로 실행하고 첫 탈락 사유를 반환함.

    순서: 길이 · 한 문장 → 숫자 일치 → 금칙어 → 시설 이름(ai-service-design.md 4.2 출력 가드레일 3 ~ 6).
    반환값: 모두 통과면 passed=True, reason=None임.
    """
    if not _check_length(sentence):
        return SentenceCheckResult(False, TemplateReason.VALIDATION_LENGTH)
    if not _check_numbers(sentence, material):
        return SentenceCheckResult(False, TemplateReason.VALIDATION_NUMBER)
    if not _check_forbidden(sentence, forbidden_words):
        return SentenceCheckResult(False, TemplateReason.VALIDATION_FORBIDDEN_WORD)
    if not _check_facility_names(sentence, facility_names, generic_facility_words):
        return SentenceCheckResult(False, TemplateReason.VALIDATION_FACILITY_NAME)
    return SentenceCheckResult(True, None)


def fingerprint(course: CourseCandidate, prompt_version: str, evidence_fingerprint: str,
                embedding_config: str) -> str:
    """입력 지문 SHA-256 16진 64자(DA-9 · DA-10).

    재료: 코스 수치 · 쉼터 · 시설 이름 + 지시문 판 + 근거 지문 + 임베딩 설정. 색인 세대 이름은 넣지 않음
    (근거가 실제로 바뀐 경우에만 문장을 다시 만들게 함).
    """
    payload = {
        "course": {
            "course_id": course.course_id,
            "distance_km": course.distance_km,
            "standard_walk_minutes": course.standard_walk_minutes,
            "ascent_level": course.ascent_level,
            "stair_level": course.stair_level,
            "shelter_count": course.shelter_count,
            "average_shelter_interval_minutes": course.average_shelter_interval_minutes,
            "max_shelter_interval_minutes": course.max_shelter_interval_minutes,
            "last_checked_date": course.last_checked_date.isoformat() if course.last_checked_date else None,
            "facility_names": sorted(course.facility_names),
        },
        "prompt_version": prompt_version,
        "evidence_fingerprint": evidence_fingerprint,
        "embedding_config": embedding_config,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def is_nightly_retry_target(reason: TemplateReason | None) -> bool:
    """밤 재시도 대상 사유인지 판정함."""
    return reason in NIGHTLY_RETRY_REASONS
