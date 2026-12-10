"""처리한 사건 번호(멱등 소비)."""

from datetime import datetime

from sqlalchemy import text

from app.application.ports import ProcessedEventPort
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, to_db


class MariaDbProcessedEventRepository(ProcessedEventPort):
    """processed_event 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def is_processed(self, event_id: str) -> bool:
        """이미 처리했는지(행 잠금으로 동시 소비 막음)."""
        with self._uow.connection() as conn:
            row = conn.execute(
                text("SELECT 1 FROM processed_event WHERE event_id = :e FOR UPDATE"), {"e": event_id}
            ).first()
        return row is not None

    def mark_processed(self, event_id: str, event_type: str, processed_at: datetime) -> None:
        """처리 완료 기록."""
        with self._uow.connection() as conn:
            conn.execute(
                text("INSERT IGNORE INTO processed_event (event_id, event_type, processed_at) VALUES (:e, :t, :p)"),
                {"e": event_id, "t": event_type, "p": to_db(processed_at)},
            )
