"""표준 보관 기간 정리(아웃박스 · 처리한 사건 · 끝난 예약)."""

from datetime import datetime, timedelta

from sqlalchemy import text

from app.application.models.common import RetentionPolicy
from app.application.ports import RetentionPort
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, to_db


class MariaDbRetentionRepository(RetentionPort):
    """기간 지난 운영 줄 삭제."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def purge_expired(self, now: datetime, policy: RetentionPolicy) -> dict[str, int]:
        """표별 삭제 수 반환."""
        with self._uow.transaction(), self._uow.connection() as conn:
            sent = conn.execute(
                text("DELETE FROM outbox WHERE status = 'SENT' AND sent_at < :t"),
                {"t": to_db(now - timedelta(days=policy.outbox_sent_days))},
            ).rowcount
            failed = conn.execute(
                text("DELETE FROM outbox WHERE status = 'FAILED' AND occurred_at < :t"),
                {"t": to_db(now - timedelta(days=policy.outbox_failed_days))},
            ).rowcount
            processed = conn.execute(
                text("DELETE FROM processed_event WHERE processed_at < :t"),
                {"t": to_db(now - timedelta(days=policy.processed_event_days))},
            ).rowcount
            jobs = conn.execute(
                text("DELETE FROM schedule_job WHERE status IN ('DONE', 'CANCELLED') AND due_at < :t"),
                {"t": to_db(now - timedelta(days=policy.schedule_closed_days))},
            ).rowcount
        return {"outbox_sent": sent, "outbox_failed": failed, "processed_event": processed, "schedule_job": jobs}
