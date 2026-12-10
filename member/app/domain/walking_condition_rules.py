"""걷기 조건 규칙(S-1 · E-1): 동의한 분 정보로만 약한 쪽 기준 조건을 만듦."""
from dataclasses import dataclass

from app.domain.entities import Person
from app.domain.enums import AgeBand, CoupleConsentStatus, FitnessLevel
from app.domain.profile_rules import fitness_of, most_conservative_level, older_of, weaker_of


@dataclass(frozen=True)
class WalkingCondition:
    """부부 걷기 조건(이름 · 전화번호 · 사람별 체력 없음)."""

    consent_status: CoupleConsentStatus
    weaker_fitness_level: FitnessLevel | None
    age_band: AgeBand | None


def consent_status_of(consented_count: int) -> CoupleConsentStatus:
    """동의한 사람 수를 부부 동의 상태로 바꿈."""
    if consented_count <= 0:
        return CoupleConsentStatus.NONE
    if consented_count == 1:
        return CoupleConsentStatus.ONE
    return CoupleConsentStatus.BOTH


def build_condition(consented: list[Person], couple_size: int) -> WalkingCondition:
    """동의한 분 정보로 걷기 조건을 만듦.

    배우자가 동의하지 않았으면 그분 체력을 모르므로 가장 보수적인 단계를 씀. 동의한 분이 없으면 비움.
    """
    status = consent_status_of(len(consented))
    if status == CoupleConsentStatus.NONE:
        return WalkingCondition(status, None, None)
    levels = [fitness_of(p.walking_pace) for p in consented if p.walking_pace is not None]
    weaker = weaker_of(levels) if len(consented) >= couple_size else most_conservative_level()
    bands = [p.age_band for p in consented if p.age_band is not None]
    return WalkingCondition(status, weaker or most_conservative_level(), older_of(bands))
