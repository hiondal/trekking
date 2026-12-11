"""MariaDB 처리한 사건 저장소 어댑터(멱등 소비)."""
from datetime import datetime

from sqlalchemy.dialects.mysql import insert

from app.application.ports import ProcessedEventPort
from app.infrastructure.database import DbSessionContext, affected_rows
from app.infrastructure.orm_models import ProcessedEventRow


class MariaDbProcessedEventRepository(ProcessedEventPort):
    """ProcessedEventPort를 INSERT IGNORE로 구현함. 중복 키는 오류 없이 '이미 처리함'으로 알림."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    def mark_processed(self, event_id: str, event_type: str, now: datetime) -> bool:
        """처음 보는 사건이면 기록하고 True, 이미 있으면 False를 반환함."""
        with self._context.session() as session:
            statement = insert(ProcessedEventRow).prefix_with("IGNORE").values(
                event_id=event_id, event_type=event_type, processed_at=now)
            return bool(affected_rows(session.execute(statement)))
