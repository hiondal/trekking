"""추천 순서 · 비교 묶음 · 문장 종류 · 동의 철회 범위 규칙(EV-1, UFR-CRSE-030b, DA-13). 외부 의존 없음."""
import hashlib

from app.domain.entities import SentenceKey
from app.domain.enums import Season, SentenceStatus, SentenceType, WeatherBand

STAGES: tuple[int, ...] = (1, 2, 3)  # 추천 기준 단계(약한 쪽 체력 LOW 1 · MEDIUM 2 · HIGH 3)

# 회원 서비스 FitnessLevel → 단계 숫자. 단계는 순위 · 조합 키에만 씀
_FITNESS_STAGE: dict[str, int] = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

# E-2 철회 종류 → AI 데이터 처리 범위(DA-13, 인사이트 법률 검토)
SCOPE_ALL = "ALL"  # 부부 5개 표 삭제 + 철회 기록 + E-8
SCOPE_WALK_HISTORY = "WALK_HISTORY"  # 그 부부 walk_record만 삭제 + 이력 판 + 1 + 재계산(철회 기록 · E-8 없음)
SCOPE_NONE = "NONE"  # 처리한 사건만 기록
_WITHDRAWAL_SCOPES: dict[str, str] = {
    "WITHDRAWAL": SCOPE_ALL,
    "DELETION": SCOPE_ALL,
    "PROCESSING_SUSPENSION": SCOPE_ALL,
    "FITNESS_CONSENT_WITHDRAWAL": SCOPE_ALL,
    "LOCATION_CONSENT_WITHDRAWAL": SCOPE_WALK_HISTORY,
    "OPTIONAL_CONSENT_WITHDRAWAL": SCOPE_NONE,
}


def fitness_stage(weaker_fitness_level: str) -> int:
    """E-1 약한 쪽 체력 값(LOW · MEDIUM · HIGH)을 단계 숫자로 바꿈.

    예외: 모르는 값이면 ValueError(처리 실패 → 재전달 → 실패 대기열)를 발생시킴.
    """
    if weaker_fitness_level not in _FITNESS_STAGE:
        raise ValueError(f"알 수 없는 체력 값: {weaker_fitness_level}")
    return _FITNESS_STAGE[weaker_fitness_level]


def should_apply_profile(received_profile_version: int, stored_profile_version: int | None, consent_version: int,
                         withdrawn_consent_version: int | None) -> bool:
    """늦게 도착한 E-1을 버릴지 판단함(EV-1, NFR-C07).

    받은 프로필 판이 저장 판보다 크고, 받은 동의 판이 철회한 동의 판보다 클 때만 반영함.
    """
    newer_profile = stored_profile_version is None or received_profile_version > stored_profile_version
    after_withdrawal = withdrawn_consent_version is None or consent_version > withdrawn_consent_version
    return newer_profile and after_withdrawal


def assign_comparison_group(pseudonym_id: str, ratio: float) -> bool:
    """가명 번호 해시로 비교 묶음을 고정 배정함(같은 번호면 언제나 같은 결과, UFR-CRSE-030b 시나리오 4).

    인자: ratio는 비교 묶음 비율 0 ~ 1(설정값).
    """
    digest = hashlib.sha256(pseudonym_id.encode("utf-8")).hexdigest()
    position = int(digest[:8], 16) / 0xFFFFFFFF  # 0 ~ 1 사이 고른 값
    return position < ratio


def make_sentence_key(course_id: str, weather_band: WeatherBand, stage: int, season: Season) -> SentenceKey:
    """문장 조합 키를 만듦. 부부 정보는 키에 넣지 않음.

    예외: stage가 1 ~ 3이 아니면 ValueError를 발생시킴.
    """
    if stage not in STAGES:
        raise ValueError(f"추천 기준 단계는 1 ~ 3이어야 함: {stage}")
    return SentenceKey(course_id=course_id, weather_band=weather_band, stage=stage, season=season)


def decide_sentence_type(in_comparison_group: bool, status: SentenceStatus) -> SentenceType:
    """카드 문장 종류: 비교 묶음 → COMPARISON_TEMPLATE, 검사 통과 문장 있음 → AI, 그 밖 → TEMPLATE."""
    if in_comparison_group:
        return SentenceType.COMPARISON_TEMPLATE
    if status is SentenceStatus.AI_READY:
        return SentenceType.AI
    return SentenceType.TEMPLATE


def decide_withdrawal_scope(withdrawal_type: str) -> str:
    """E-2 철회 종류별 처리 범위(ALL · WALK_HISTORY · NONE)를 정함(DA-13).

    예외: 6종 밖의 값이면 ValueError를 발생시킴(처리 실패 → 재전달 → 실패 대기열).
    """
    if withdrawal_type not in _WITHDRAWAL_SCOPES:
        raise ValueError(f"알 수 없는 철회 종류: {withdrawal_type}")
    return _WITHDRAWAL_SCOPES[withdrawal_type]
