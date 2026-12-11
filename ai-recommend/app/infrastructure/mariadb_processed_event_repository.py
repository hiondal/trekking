"""ProcessedEventPort 구현(processed_event 표)."""
from uuid import UUID

from sqlalchemy import text

from app.application.ports import ProcessedEventPort
from app.infrastructure.mariadb_unit_of_work import SessionFactory


class MariaDbProcessedEventRepository(ProcessedEventPort):
    """처리한 사건 번호(최소 한 번 전달 대비 중복 제거)."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def is_processed(self, event_id: UUID) -> bool:
        """이미 처리했는지."""
        with self._session_factory() as conn:
            found = conn.execute(text("SELECT 1 FROM processed_event WHERE event_id = :id"),
                                 {"id": str(event_id)}).first()
        return found is not None

    def mark_processed(self, event_id: UUID, event_type: str) -> None:
        """처리 기록(이미 있으면 무시)."""
        with self._session_factory() as conn:
            conn.execute(text("INSERT IGNORE INTO processed_event (event_id, event_type) VALUES (:id, :t)"),
                         {"id": str(event_id), "t": event_type[:60]})
