"""MariaDB 감사 기록 저장소 어댑터(추가 전용)."""
from datetime import datetime

from sqlalchemy import func, select

from app.application.ports import AuditLogRepositoryPort
from app.domain.entities import AuditEntry
from app.infrastructure.database import DbSessionContext
from app.infrastructure.orm_models import AuditLogRow


class MariaDbAuditLogRepository(AuditLogRepositoryPort):
    """AuditLogRepositoryPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    def add(self, entry: AuditEntry) -> None:
        """감사 기록 한 줄을 추가함."""
        with self._context.session() as session:
            session.add(AuditLogRow(actor_id=entry.actor_id, actor_role=entry.actor_role, action=entry.action,
                                    target_id=entry.target_id, reason=entry.reason, occurred_at=entry.occurred_at))
            session.flush()

    def count_since(self, action: str, target_id: str, since: datetime) -> int:
        """시작 시각 이후 같은 일 · 대상의 기록 수를 반환함."""
        with self._context.session() as session:
            return int(session.execute(select(func.count()).select_from(AuditLogRow).where(
                AuditLogRow.action == action, AuditLogRow.target_id == target_id,
                AuditLogRow.occurred_at >= since)).scalar_one())

    def latest_time(self, action: str, target_id: str) -> datetime | None:
        """같은 일 · 대상의 가장 최근 기록 시각을 반환함."""
        with self._context.session() as session:
            return session.execute(select(func.max(AuditLogRow.occurred_at)).where(
                AuditLogRow.action == action, AuditLogRow.target_id == target_id)).scalar_one_or_none()
