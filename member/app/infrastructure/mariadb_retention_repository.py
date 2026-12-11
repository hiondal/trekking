"""MariaDB 보관 기간 정리 어댑터."""
from datetime import datetime, timedelta

from sqlalchemy import delete

from app.application.models.messaging import OutboxStatus
from app.application.models.policy import RetentionPolicy
from app.application.ports import RetentionPort
from app.infrastructure.database import DbSessionContext, affected_rows
from app.infrastructure.orm_models import (
    OutboxRow,
    ProcessedEventRow,
    SmsLogRow,
    VerificationCodeRow,
)


class MariaDbRetentionRepository(RetentionPort):
    """RetentionPort를 표별 기준 시각 DELETE로 구현함."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    def purge_expired(self, now: datetime, policy: RetentionPolicy) -> dict[str, int]:
        """보관 기간이 지난 확인번호 · 문자 기록 · 보낸/실패 아웃박스 · 처리한 사건을 지우고 표별 지운 수를 반환함."""
        def before(days: int) -> datetime:
            return now - timedelta(days=days)

        with self._context.session() as session:
            def run(statement) -> int:  # noqa: ANN001
                return int(affected_rows(session.execute(statement)) or 0)

            return {
                "verification_code": run(delete(VerificationCodeRow).where(
                    VerificationCodeRow.expires_at < before(policy.codes_days))),
                "sms_log": run(delete(SmsLogRow).where(SmsLogRow.attempted_at < before(policy.sms_log_days))),
                "outbox_sent": run(delete(OutboxRow).where(
                    OutboxRow.status == OutboxStatus.SENT.value,
                    OutboxRow.sent_at < before(policy.outbox_sent_days))),
                "outbox_failed": run(delete(OutboxRow).where(
                    OutboxRow.status == OutboxStatus.FAILED.value,
                    OutboxRow.occurred_at < before(policy.outbox_failed_days))),
                "processed_event": run(delete(ProcessedEventRow).where(
                    ProcessedEventRow.processed_at < before(policy.processed_event_days))),
            }
