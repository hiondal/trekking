"""쉬어가자 알림 · 미확인 재알림 규칙."""

from datetime import datetime, timedelta

from app.domain.walk.entities import Outing, RestAlert
from app.domain.walk.enums import AlertStatus, AlertTarget, OutingStatus


def alert_recipients(outing: Outing, target: AlertTarget) -> list[str]:
    """알림 받을 사람 목록(STRONGER_FIRST는 판정 기준 참여자가 아닌 쪽만)."""
    if target == AlertTarget.STRONGER_FIRST:
        return [p.person_id for p in outing.participants if p.person_id != outing.pacesetter_person_id]
    return [p.person_id for p in outing.participants]


def reminder_due_at(decided_at: datetime, reminder_minutes: int) -> datetime:
    """미확인 재알림 예정 시각."""
    return decided_at + timedelta(minutes=reminder_minutes)


def needs_reminder(alert: RestAlert, outing_status: OutingStatus) -> bool:
    """재알림 필요 여부(확인 · 재알림됨 · 나들이 끝남이면 불필요)."""
    return alert.status == AlertStatus.SENT and outing_status == OutingStatus.IN_PROGRESS


def status_after_ack(current: AlertStatus) -> AlertStatus:
    """확인 뒤 알림 상태(이미 재알림이면 상태 유지)."""
    if current == AlertStatus.RESENT:
        return AlertStatus.RESENT
    return AlertStatus.ACKNOWLEDGED
