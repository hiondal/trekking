"""담은 코스 규칙(UFR-CRSE-060). 가까운 날 순 정렬과 통제 변경 알림 판정."""

from __future__ import annotations

from datetime import date, datetime

from app.domain.entities import SavedCourse


def is_past_date(planned: date | None, today: date) -> bool:
    """갈 날짜가 오늘보다 앞인지 판정함(오늘은 허용)."""
    return planned is not None and planned < today


def sort_saved(items: list[SavedCourse]) -> list[SavedCourse]:
    """가까운 날 순, 같은 날은 담은 순서, 날짜 없는 코스는 아래로 정렬함."""
    return sorted(items, key=lambda s: (s.planned_date is None, s.planned_date or date.max, s.saved_at))


def has_control_alert(changed_at: datetime | None, saved_at: datetime) -> bool:
    """담은 뒤 통제 상태가 바뀌었는지 판정함."""
    return changed_at is not None and changed_at > saved_at
