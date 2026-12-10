"""나들이 서비스 공통 도메인 값."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")


@dataclass(frozen=True)
class MeasuredRecord:
    """휴대폰이 잰 걸은 시간 · 거리 · 쉼 횟수(없으면 None)."""

    walked_minutes: int | None = None
    distance_meters: int | None = None
    rest_count: int | None = None


def kst_date(moment: datetime) -> date:
    """UTC 시각을 한국 날짜로 바꿈."""
    return to_utc(moment).astimezone(KST).date()


def to_utc(moment: datetime) -> datetime:
    """시각을 UTC 기준 시각으로 맞춤(시간대 없으면 UTC로 봄)."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def kst_day_start_utc(day: date) -> datetime:
    """한국 날짜 0시를 UTC 시각으로 바꿈."""
    return datetime(day.year, day.month, day.day, tzinfo=KST).astimezone(UTC)
