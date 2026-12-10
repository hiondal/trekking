"""권리 요청 규칙: 기한 · 기한 표시 · 요청 번호 · 종류별 처리 방식."""
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.enums import (
    ConsentType,
    DeadlineFlag,
    RightsRequestStatus,
    RightsRequestType,
    WithdrawalType,
)


@dataclass(frozen=True)
class RightsAction:
    """요청 종류별 처리 방식."""

    withdraw_types: tuple[ConsentType, ...]
    withdrawal_type: WithdrawalType | None
    delete_person: bool
    apply_correction: bool


_ACTIONS: dict[RightsRequestType, RightsAction] = {
    RightsRequestType.CORRECTION: RightsAction((), None, False, True),
    RightsRequestType.WITHDRAWAL: RightsAction(tuple(ConsentType), WithdrawalType.WITHDRAWAL, True, False),
    RightsRequestType.DELETION: RightsAction(tuple(ConsentType), WithdrawalType.DELETION, True, False),
    RightsRequestType.PROCESSING_SUSPENSION: RightsAction(
        (ConsentType.FITNESS_INFO,), WithdrawalType.PROCESSING_SUSPENSION, False, False),
    RightsRequestType.OPTIONAL_CONSENT_OFF: RightsAction(
        (ConsentType.OPTIONAL,), WithdrawalType.OPTIONAL_CONSENT_WITHDRAWAL, False, False),
    RightsRequestType.LOCATION_CONSENT_WITHDRAWAL: RightsAction(
        (ConsentType.LOCATION,), WithdrawalType.LOCATION_CONSENT_WITHDRAWAL, False, False),
    RightsRequestType.LOCATION_RECORD_DELETION: RightsAction((), None, False, False),
    RightsRequestType.LOCATION_USAGE_HISTORY: RightsAction((), None, False, False),
    RightsRequestType.MEMORY_MAP_OFF: RightsAction((), None, False, False),
}


def action_for(request_type: RightsRequestType) -> RightsAction:
    """요청 종류의 처리 방식을 반환함(위치 · 확인자료 요청은 처리 결과만 기록)."""
    return _ACTIONS[request_type]


def due_date_of(received_on: date, due_days: int) -> date:
    """처리 기한(받은 날 + 기한 일수)을 계산함."""
    return received_on + timedelta(days=due_days)


def deadline_flag(received_on: date, due_on: date, today: date, imminent_days: int,
                  status: RightsRequestStatus) -> DeadlineFlag:
    """기한 표시를 계산함. 받은 날 + 임박 일수부터 임박, 기한을 넘기면 넘김. 처리 완료는 보통."""
    if status == RightsRequestStatus.COMPLETED:
        return DeadlineFlag.NORMAL
    if today > due_on:
        return DeadlineFlag.OVERDUE
    if today >= received_on + timedelta(days=imminent_days):
        return DeadlineFlag.IMMINENT
    return DeadlineFlag.NORMAL


def request_id_prefix(received_on: date) -> str:
    """요청 번호 앞부분(RR-YYYYMMDD-)을 만듦."""
    return f"RR-{received_on.strftime('%Y%m%d')}-"


def format_request_id(prefix: str, sequence: int) -> str:
    """요청 번호(RR-YYYYMMDD-NNNN)를 만듦."""
    return f"{prefix}{sequence:04d}"
