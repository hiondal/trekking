"""무응답 판정 규칙."""

from datetime import datetime, timedelta


def is_inactive(last_activity_at: datetime | None, now: datetime, threshold_minutes: int) -> bool:
    """마지막 활동 뒤 기준 분 이상 지났는지 판정(기준 시각 포함)."""
    if last_activity_at is None:
        return False
    return now - last_activity_at >= timedelta(minutes=threshold_minutes)


def inactivity_cutoff(now: datetime, threshold_minutes: int) -> datetime:
    """무응답 후보를 고를 기준 시각."""
    return now - timedelta(minutes=threshold_minutes)
