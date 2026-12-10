"""위치 보유 기간 규칙."""

from datetime import date, datetime, timedelta

from app.domain.entities import kst_date
from app.domain.walk.enums import WithdrawalType

LOCATION_WITHDRAWAL_TYPES = frozenset(
    {
        WithdrawalType.WITHDRAWAL,
        WithdrawalType.DELETION,
        WithdrawalType.PROCESSING_SUSPENSION,
        WithdrawalType.LOCATION_CONSENT_WITHDRAWAL,
    }
)


def expires_on(base: datetime, retention_days: int) -> date:
    """기준 시각의 한국 날짜 + 보유 일수."""
    return kst_date(base) + timedelta(days=retention_days)


def affects_location(withdrawal_type: str) -> bool:
    """동의 철회 종류가 위치 기록 삭제 대상인지 판정(체력 · 선택 동의 철회는 위치와 무관)."""
    return withdrawal_type in {item.value for item in LOCATION_WITHDRAWAL_TYPES}
