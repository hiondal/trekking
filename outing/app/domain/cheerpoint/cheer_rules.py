"""응원 열림 · 보내기 규칙."""

from datetime import datetime, timedelta

CHEER_RECEIVE_ITEM = "CHEER_RECEIVE"


def can_open(last_opened_at: datetime | None, rest_started_at: datetime, interval_minutes: int) -> bool:
    """같은 나들이에서 직전 응원 열림 뒤 간격 이상 지났을 때만 열림(경계 포함 열림)."""
    if last_opened_at is None:
        return True
    return rest_started_at - last_opened_at >= timedelta(minutes=interval_minutes)


def child_allowed(child_visibility: dict[str, list[str]], child_id: str) -> bool:
    """부모님이 그 자녀에게 응원 받기를 켰는지 판정."""
    return CHEER_RECEIVE_ITEM in child_visibility.get(child_id, [])


def within_pending_limit(pending_count: int, limit: int) -> bool:
    """대기 응원이 한도 미만이면 저장 가능."""
    return pending_count < limit
