"""부부 정보 규칙: 걸음 빠르기 ↔ 체력 단계, 닉네임, 고칠 항목 반영."""
import re

from app.domain.entities import Person
from app.domain.enums import AgeBand, FitnessLevel, WalkingPaceOption

_NICKNAME = re.compile(r"[가-힣A-Za-z0-9]+( [가-힣A-Za-z0-9]+)*")
_NICKNAME_MAX_LENGTH = 10
_PACE_TO_FITNESS = {
    WalkingPaceOption.GENTLE: FitnessLevel.LOW,
    WalkingPaceOption.STEADY: FitnessLevel.MEDIUM,
    WalkingPaceOption.BRISK: FitnessLevel.HIGH,
}
_FITNESS_ORDER = [FitnessLevel.LOW, FitnessLevel.MEDIUM, FitnessLevel.HIGH]
_AGE_ORDER = list(AgeBand)


def is_valid_nickname(nickname: str) -> bool:
    """부부 닉네임 규칙(한글 · 영어 · 숫자, 단어 사이 띄어쓰기 한 칸, 띄어쓰기 포함 1 ~ 10자)을 확인함."""
    return len(nickname) <= _NICKNAME_MAX_LENGTH and _NICKNAME.fullmatch(nickname) is not None


def fitness_of(pace: WalkingPaceOption) -> FitnessLevel:
    """걸음 빠르기를 체력 단계 코드로 바꿈."""
    return _PACE_TO_FITNESS[pace]


def weaker_of(levels: list[FitnessLevel]) -> FitnessLevel | None:
    """여러 체력 단계 중 약한 쪽을 반환함."""
    if not levels:
        return None
    return min(levels, key=_FITNESS_ORDER.index)


def most_conservative_level() -> FitnessLevel:
    """정보가 모자랄 때 쓰는 가장 보수적인 체력 단계."""
    return _FITNESS_ORDER[0]


def older_of(bands: list[AgeBand]) -> AgeBand | None:
    """여러 연령대 중 많은 쪽을 반환함."""
    if not bands:
        return None
    return max(bands, key=_AGE_ORDER.index)


def apply_person_corrections(person: Person, age_band: AgeBand | None, pace: WalkingPaceOption | None) -> bool:
    """고칠 항목만 사람 정보에 반영하고 바뀐 것이 있으면 True를 반환함."""
    changed = False
    if age_band is not None and age_band != person.age_band:
        person.age_band = age_band
        changed = True
    if pace is not None and pace != person.walking_pace:
        person.walking_pace = pace
        changed = True
    return changed
