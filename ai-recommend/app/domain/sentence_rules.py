"""이유 문장 재료 고르기 · 출력 검사 · 입력 지문 규칙(UFR-CRSE-030a · 030b). LLM 없이 시험 가능한 순수 함수."""
import hashlib
import json
import re
from dataclasses import dataclass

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


# ───────── 사실 대조(코스 DB 값 ↔ 문장 표현) ─────────
# 근거: ai-service-design.md 6장 서두 "원천이 DB 행인 값(거리 · 시간 · 난이도 · 노면)은 코스 서비스가 E-3로 준 DB 값만 씀",
# 6.2 숫자 규칙 "서로 다르면 DB 우선". 근거 글이 '쉼터가 고르게'라고 해도 DB 쉼터 수 · 간격이 받쳐 주지 않으면 탈락.
# 기준값은 출발값(가정). 운영 중 탈락 사유 통계를 보고 조정
MANY_SHELTERS_MIN = 3  # '쉼터가 많아 · 여러 곳 · 곳곳 · 고르게'를 말할 수 있는 최소 쉼터 수
SHORT_INTERVAL_MAX_MINUTES = 25.0  # '쉼터 간격이 짧아 · 자주 쉬어'를 말할 수 있는 평균 간격 상한(단계 한도 40분의 약 60%)
SHORT_DISTANCE_MAX_KM = 4.0  # '거리가 짧아 · 짧은 길'을 말할 수 있는 거리 상한
SHORT_WALK_MAX_MINUTES = 60  # '금방 · 오래 걸리지 않아'를 말할 수 있는 표준 걷는 시간 상한
FLAT_ASCENT_LEVELS = frozenset({"LOW"})  # '완만 · 평탄 · 오르막 없음'을 말할 수 있는 오르막 정도
FEW_STAIR_LEVELS = frozenset({"LOW"})  # '계단이 (거의) 없어'를 말할 수 있는 계단 정도
TOILET_WORD = "화장실"

_INTERVAL_SHORT = re.compile(r"(?:쉼터사이|간격)[이가은는도]?(?:짧|좁|촘촘|가깝|가까)|(?:짧은|촘촘한|가까운)(?:쉼터)?간격|자주쉬")
_INTERVAL_PHRASE = re.compile(r"(?:쉼터)?(?:사이)?간격[이가은는도]?(?:짧|좁|촘촘|가깝|가까)[은아고게워운]?")
_SHELTER_MANY = re.compile(r"쉼터[가이는도]?(?:많|여러|곳곳|넉넉|충분|풍부|고르게|군데군데)"
                           r"|(?:많은|여러|곳곳에|곳곳의|넉넉한|충분한|풍부한|여러곳)쉼터")
_SHELTER_NEGATED = re.compile(r"쉼터[가이는도]?(?:없|부족|드물)")
_TOILET_NEGATED = re.compile(r"화장실[이가은는도]?(?:없|부족|멀)")
_DISTANCE_SHORT = re.compile(r"거리[가이는도]?(?:짧|가깝|가까)|짧은(?:거리|길|코스|산책)|가까운거리")
_TIME_SHORT = re.compile(r"금방|오래걸리지않|시간[이가]?짧|짧은시간|잠깐이면")
_FLAT = re.compile(r"완만|평탄|평평|(?:오르막|경사)[이가]?(?:거의)?없|경사[가]?(?:낮|느슨)")
_FEW_STAIRS = re.compile(r"계단[이가]?(?:거의)?없|계단없")
_COUNT_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:곳|개|군데)")
_KM_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:km|킬로)", re.IGNORECASE)
_MINUTE_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*분")
_HOUR_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*시간")


@dataclass(frozen=True)
class FactViolation:
    """사실 대조 위반 1건. feedback은 재작성 지시용 글(재료 값만 담고 시설 이름 · 단계는 넣지 않음)."""

    code: str
    feedback: str


def _same(value: float, target: float | None) -> bool:
    return target is not None and abs(value - float(target)) < 0.05


def _toilet_count(course: CourseCandidate) -> int:
    return sum(1 for name in course.facility_names if TOILET_WORD in name)


def _unit_violations(sentence: str, course: CourseCandidate) -> list[FactViolation]:
    """숫자 + 단위가 맞는 사실에 붙었는지: 'N곳'은 쉼터 수 · 화장실 수, 'Nkm'는 거리, 'N분'은 걷는 시간 · 쉼터 간격."""
    found: list[FactViolation] = []
    counts = {float(course.shelter_count), float(_toilet_count(course))}
    if any(float(value) not in counts for value in _COUNT_UNIT.findall(sentence)):
        found.append(FactViolation("COUNT_MISMATCH", f"'곳 · 개' 앞 숫자가 쉼터_수 {course.shelter_count}와 다름"))
    if any(not _same(float(value), course.distance_km) for value in _KM_UNIT.findall(sentence)):
        found.append(FactViolation("DISTANCE_MISMATCH", f"km 앞 숫자가 거리_km {course.distance_km}와 다름"))
    minutes = [course.standard_walk_minutes, course.average_shelter_interval_minutes]
    if any(not any(_same(float(value), item) for item in minutes) for value in _MINUTE_UNIT.findall(sentence)):
        found.append(FactViolation("MINUTES_MISMATCH", "'분' 앞 숫자가 표준_걷는_시간_분 · 쉼터_사이_평균_분과 다름"))
    if any(not _same(float(value) * 60, course.standard_walk_minutes) for value in _HOUR_UNIT.findall(sentence)):
        found.append(FactViolation("HOURS_MISMATCH", "'시간' 앞 숫자가 표준_걷는_시간_분과 다름"))
    return found


def check_facts(sentence: str, course: CourseCandidate) -> list[FactViolation]:
    """문장 표현이 코스 DB 사실값(쉼터 수 · 간격 · 화장실 · 거리 · 시간 · 오르막 · 계단)과 어긋나는지 대조함.

    방법: 띄어쓰기를 지운 글에서 주장 표현을 찾고, 그 주장을 받쳐 주는 DB 값인지 기준값으로 판정함.
    값이 없는(미확인) 사실을 주장해도 위반으로 봄(근거 없는 단정). 근거 글보다 DB 값이 우선임.
    반환값: 위반 목록(빈 목록이면 통과). 예시: 쉼터 1곳 코스에 "쉼터가 많아 편해요" → SHELTER_MANY.
    """
    compact = _compact(sentence)
    found = _unit_violations(sentence, course)
    interval = course.average_shelter_interval_minutes
    if _INTERVAL_SHORT.search(compact) and (interval is None or interval > SHORT_INTERVAL_MAX_MINUTES):
        found.append(FactViolation("SHELTER_INTERVAL_SHORT",
                                   f"쉼터_사이_평균_분이 {interval if interval is not None else '미확인'}인데 "
                                   "쉼터 간격이 짧다 · 자주 쉰다고 씀"))
    if _SHELTER_MANY.search(compact) and course.shelter_count < MANY_SHELTERS_MIN:
        found.append(FactViolation("SHELTER_MANY", f"쉼터_수가 {course.shelter_count}인데 쉼터가 많다 · 여러 곳이라고 씀"))
    if (course.shelter_count == 0 and "쉼터" in compact and not _SHELTER_NEGATED.search(compact)):
        found.append(FactViolation("SHELTER_ABSENT", "쉼터_수가 0인데 쉼터가 있다고 씀"))
    if TOILET_WORD in compact:
        has_toilet = _toilet_count(course) > 0
        negated = _TOILET_NEGATED.search(compact) is not None
        if negated and has_toilet:
            found.append(FactViolation("TOILET_CONTRADICT", "화장실이 있는 코스인데 없다 · 멀다고 씀"))
        if not negated and not has_toilet:
            found.append(FactViolation("TOILET_ABSENT", "확인되지 않은 화장실을 말함"))
    rest = _INTERVAL_PHRASE.sub("", compact)  # '간격이 짧은 길'의 '짧은 길'을 거리 주장으로 잘못 보지 않게 뺌
    if _DISTANCE_SHORT.search(rest) and (course.distance_km is None or course.distance_km > SHORT_DISTANCE_MAX_KM):
        found.append(FactViolation("DISTANCE_SHORT",
                                   f"거리_km가 {course.distance_km if course.distance_km is not None else '미확인'}인데 "
                                   "거리가 짧다고 씀"))
    minutes = course.standard_walk_minutes
    if _TIME_SHORT.search(rest) and (minutes is None or minutes > SHORT_WALK_MAX_MINUTES):
        found.append(FactViolation("WALK_TIME_SHORT",
                                   f"표준_걷는_시간_분이 {minutes if minutes is not None else '미확인'}인데 금방 걷는다고 씀"))
    if _FLAT.search(compact) and course.ascent_level not in FLAT_ASCENT_LEVELS:
        found.append(FactViolation("FLAT_UNSUPPORTED", "코스 자료로 확인되지 않는 '완만 · 평탄 · 오르막 없음'을 씀"))
    if _FEW_STAIRS.search(compact) and course.stair_level not in FEW_STAIR_LEVELS:
        found.append(FactViolation("STAIRS_UNSUPPORTED", "코스 자료로 확인되지 않는 '계단 없음'을 씀"))
    return found


def fact_reason(violations: list[FactViolation]) -> TemplateReason:
    """사실 위반을 기존 틀 사유로 바꿈(코스 서비스 · 화면 계약의 9값 안, 새 값을 만들지 않음).

    화장실 · 시설 사실 → VALIDATION_FACILITY_NAME, 그 밖(수량 · 간격 · 거리 · 시간 · 오르막 · 계단) → VALIDATION_NUMBER.
    """
    if violations and all(item.code.startswith("TOILET_") for item in violations):
        return TemplateReason.VALIDATION_FACILITY_NAME
    return TemplateReason.VALIDATION_NUMBER


def fact_feedback(violations: list[FactViolation]) -> str:
    """재작성 피드백 글: 사실 위반 내용 + '재료 값과 맞게 다시 쓰기'."""
    reasons = "; ".join(dict.fromkeys(item.feedback for item in violations))
    return f"코스 사실과 어긋남: {reasons}. <material> 값과 맞는 표현만 쓰거나 그 내용을 빼고 다시 씀"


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
