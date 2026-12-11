"""메인 추천 안전 필터(NFR-E05 · NFR-D04 · FR-014). 순서 · 제외 판단에 AI를 쓰지 않음."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from app.domain.control_rules import decide_control_status, is_within_periods
from app.domain.entities import Course
from app.domain.enums import ControlSourceType, ControlStatus, FitnessLevel, SlopeLevel
from app.domain.walk_time_rules import expected_walk_minutes, interval_stats


@dataclass(frozen=True)
class FitnessLimit:
    """체력 단계별 거리 · 걷는 시간 · 경사 한도(설정 표 fitness_limits)."""

    max_walk_minutes: int
    max_distance_km: float
    max_slope: SlopeLevel


@dataclass(frozen=True)
class SafetyPolicy:
    """안전 필터 설정값 묶음. 모두 설정 표에서 읽음."""

    stale_after_hours: int
    fire_caution_periods: list[tuple[str, str]]
    fitness_weights: dict[str, float]
    fitness_limits: dict[str, FitnessLimit]
    slope_rank: dict[str, int]


def is_fire_caution_period(today: date, policy: SafetyPolicy) -> bool:
    """오늘이 산불조심기간(설정값 날짜)인지 판정함."""
    return is_within_periods(today, policy.fire_caution_periods)


def _exceeds_fitness(course: Course, level: FitnessLevel, policy: SafetyPolicy) -> bool:
    """약한 쪽 체력 기준 거리 · 걷는 시간 · 경사 한도를 넘는지 판정함.

    방법: 확인 안 된 경사는 설정 slope_rank의 UNCONFIRMED 순위로 비교해 보수적으로 판단함.
    """
    limit = policy.fitness_limits[level.value]
    stats = interval_stats(course)
    if stats.total_standard_minutes is not None:
        if expected_walk_minutes(stats.total_standard_minutes, level, policy.fitness_weights) > limit.max_walk_minutes:
            return True
    if course.distance_km is not None and course.distance_km > limit.max_distance_km:
        return True
    max_rank = policy.slope_rank[limit.max_slope.value]
    return any(policy.slope_rank[s.value] > max_rank for s in (course.ascent_level, course.stair_level))


def passes_safety_filter(course: Course, level: FitnessLevel, now: datetime, today: date, policy: SafetyPolicy) -> bool:
    """코스가 메인 카드 후보가 될 수 있는지 판정함.

    방법: ① 통제 중 · 확인 불가 제외 ② 출처 마지막 성공 기준 시간 초과(확인 불가로 판정) 제외
    ③ 산불조심기간에는 산불 출처 값이 '통제 없음'으로 확인되지 않은 길 제외 ④ 체력 한도 초과 제외.
    """
    status = decide_control_status(course.control_sources, now, policy.stale_after_hours)
    if status != ControlStatus.NOT_CONTROLLED:
        return False
    if is_fire_caution_period(today, policy):
        for source in course.control_sources:
            if source.source_type == ControlSourceType.FOREST_FIRE_RESTRICTION and source.is_controlled is not False:
                return False
    return not _exceeds_fitness(course, level, policy)
