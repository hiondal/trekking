"""쉼터 확인 기한 규칙(NFR-D02). 6개월 기한, 3개월 안 확인 비율 목표 90%."""

from __future__ import annotations

from datetime import date

from app.domain.entities import Shelter
from app.domain.enums import ShelterCheckStatus


def add_months(value: date, months: int) -> date:
    """날짜에 개월 수를 더함. 대상 달에 같은 날이 없으면 그 달의 마지막 날로 맞춤."""
    month_index = value.month - 1 + months
    year, month = value.year + month_index // 12, month_index % 12 + 1
    for day in range(value.day, 0, -1):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError("날짜 계산 실패")


def recheck_due_date(last_checked: date, months: int) -> date:
    """다음 확인 기한 날짜(마지막 확인 + 설정 개월 수, 이 날까지는 기한 안)."""
    return add_months(last_checked, months)


def is_overdue(last_checked: date | None, today: date, months: int) -> bool:
    """확인 기한이 지났는지 판정함. 확인 기록이 없으면 지난 것으로 봄.

    예시: 6월 1일 확인, 6개월 → 12월 1일까지 기한 안, 12월 2일부터 기한 지남.
    """
    if last_checked is None:
        return True
    return today > recheck_due_date(last_checked, months)


def overdue_days(last_checked: date | None, today: date, months: int) -> int:
    """기한을 넘긴 날 수(기한 안이면 0, 기록 없음은 0으로 표시하고 목록 맨 위 정렬은 호출 쪽이 맡음)."""
    if last_checked is None:
        return 0
    return max(0, (today - recheck_due_date(last_checked, months)).days)


def effective_check_status(shelter: Shelter, today: date, months: int) -> ShelterCheckStatus:
    """저장 상태와 기한으로 화면에 보일 확인 상태를 정함(기한 지나면 RECHECKING)."""
    if is_overdue(shelter.last_checked_date, today, months):
        return ShelterCheckStatus.RECHECKING
    return shelter.check_status


def recent_check_ratio(last_checked_dates: list[date | None], today: date, recent_months: int) -> float:
    """마지막 확인이 최근 N개월 안인 쉼터 비율(0 ~ 1). 쉼터가 없으면 1로 봄(점검 대상 없음)."""
    if not last_checked_dates:
        return 1.0
    threshold = add_months(today, -recent_months)
    recent = sum(1 for d in last_checked_dates if d is not None and d >= threshold)
    return recent / len(last_checked_dates)
