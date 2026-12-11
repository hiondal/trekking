"""걷는 시간 · 쉼터 간격 계산 규칙(UFR-CRSE-030a · 050). 표준시간 × (1 + 약한 쪽 가중치)."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.entities import Course
from app.domain.enums import FitnessLevel, ShelterAvailability, ShelterType


@dataclass(frozen=True)
class IntervalStats:
    """쉼터 사이 간격 통계. 표준시간이 하나라도 빠졌으면 확인됨 False."""

    total_standard_minutes: int | None
    average_minutes: float | None
    max_minutes: int | None
    confirmed: bool


def interval_stats(course: Course) -> IntervalStats:
    """구간 표준시간으로 합계 · 평균 · 최대를 계산함.

    반환값: 구간이 없으면 모든 값 None · 확인됨 False. 일부 구간에 표준시간이 없으면 있는 값만으로
    계산하고 확인됨 False(화면은 '미확인'으로 표시)로 돌려줌.
    """
    minutes = [s.standard_minutes for s in course.segments if s.standard_minutes is not None]
    if not minutes:
        return IntervalStats(None, None, None, False)
    confirmed = len(minutes) == len(course.segments)
    return IntervalStats(sum(minutes), sum(minutes) / len(minutes), max(minutes), confirmed)


def expected_walk_minutes(total_standard_minutes: int, level: FitnessLevel, weights: dict[str, float]) -> int:
    """약한 쪽 체력 단계 기준 예상 걷는 시간(분)을 계산함.

    인자: weights는 설정 표 fitness_weights(단계 → 가중치). 없는 단계는 KeyError로 알림(설정 누락).
    예시: 표준 100분, LOW 가중치 0.5 → 150분.
    """
    return round(total_standard_minutes * (1 + weights[level.value]))


def usable_shelters(course: Course) -> list:
    """이용 불가가 아닌 쉼터 목록(문장 틀 · 확인된 수치 표 · 묶음 화장실 찾기 후보 기준)."""
    return [s for s in course.shelters if s.availability != ShelterAvailability.UNAVAILABLE]


def toilet_count(course: Course) -> int:
    """이용 불가가 아닌 화장실 수."""
    return sum(1 for s in usable_shelters(course) if s.shelter_type == ShelterType.TOILET)
