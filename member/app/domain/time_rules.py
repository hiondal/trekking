"""시각 규칙: UTC 저장 시각을 서비스 지역 날짜로 바꾸는 계산."""
from datetime import date, datetime, timedelta, timezone


def local_date(moment: datetime, utc_offset_hours: int) -> date:
    """UTC 시각을 서비스 지역(설정 오프셋) 날짜로 바꿈."""
    return moment.astimezone(timezone(timedelta(hours=utc_offset_hours))).date()


def local_day_start(moment: datetime, utc_offset_hours: int) -> datetime:
    """서비스 지역 날짜의 0시를 UTC 시각으로 반환함."""
    tz = timezone(timedelta(hours=utc_offset_hours))
    local = moment.astimezone(tz)
    return datetime(local.year, local.month, local.day, tzinfo=tz).astimezone(timezone.utc)


def seconds_until_next_local_day(moment: datetime, utc_offset_hours: int) -> int:
    """다음 지역 날짜 0시까지 남은 초(Retry-After 값)를 반환함."""
    next_start = local_day_start(moment, utc_offset_hours) + timedelta(days=1)
    return max(1, int((next_start - moment).total_seconds()))
