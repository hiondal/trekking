"""규칙 순서(FR-014). 약한 쪽에게 편한 길 → 좋아요 수 → 코스명 · 구별 이름 순."""

from __future__ import annotations

from app.domain.entities import Course
from app.domain.enums import FitnessLevel
from app.domain.walk_time_rules import expected_walk_minutes, interval_stats


def ease_key(course: Course, level: FitnessLevel, weights: dict[str, float], slope_rank: dict[str, int]) -> tuple:
    """편한 정도 정렬 키(작을수록 편함).

    방법: 오르막 · 계단 순위 합 → 최대 쉼터 간격 → 예상 걷는 시간 순으로 비교함.
    확인 안 된 값은 설정 slope_rank · 큰 값으로 두어 뒤로 보냄.
    """
    stats = interval_stats(course)
    slope = slope_rank[course.ascent_level.value] + slope_rank[course.stair_level.value]
    max_interval = stats.max_minutes if stats.max_minutes is not None else float("inf")
    walk = (
        expected_walk_minutes(stats.total_standard_minutes, level, weights)
        if stats.total_standard_minutes is not None
        else float("inf")
    )
    return (slope, max_interval, walk)


def rule_order(
    courses: list[Course], level: FitnessLevel, weights: dict[str, float], slope_rank: dict[str, int]
) -> list[Course]:
    """안전 필터를 통과한 코스를 규칙 순서로 정렬함(AI 미사용)."""
    return sorted(
        courses,
        key=lambda c: (
            ease_key(c, level, weights, slope_rank),
            -c.like_count,
            c.course_name,
            c.distinguishing_name or "",
        ),
    )
