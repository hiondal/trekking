"""MariaDB 문자 발송 기록 저장소 어댑터."""
from sqlalchemy import delete, select

from app.application.ports import SmsLogRepositoryPort
from app.domain.entities import SmsLogEntry
from app.domain.enums import SmsDeliveryStatus, SmsKind
from app.infrastructure.database import DbSessionContext, affected_rows
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.orm_models import SmsLogRow


class MariaDbSmsLogRepository(SmsLogRepositoryPort):
    """SmsLogRepositoryPort를 SQLAlchemy 세션으로 구현함. 받는 번호는 암호화해 저장함."""

    def __init__(self, context: DbSessionContext, cipher: FieldCipher):
        self._context = context
        self._cipher = cipher

    def add(self, entry: SmsLogEntry) -> None:
        """발송 기록 1건을 추가함."""
        with self._context.session() as session:
            session.add(SmsLogRow(
                log_id=entry.log_id, job_event_id=entry.job_event_id, kind=entry.kind.value,
                person_id=entry.person_id, phone_enc=self._cipher.encrypt(entry.phone_number),
                phone_hash=self._cipher.search_hash(entry.phone_number), status=entry.status.value,
                attempted_at=entry.attempted_at, failure_reason=entry.failure_reason))
            session.flush()

    def latest_for_person(self, person_id: str, kind: SmsKind) -> SmsLogEntry | None:
        """사람 · 문자 종류의 가장 최근 기록을 반환함."""
        with self._context.session() as session:
            row = session.execute(select(SmsLogRow).where(SmsLogRow.person_id == person_id,
                                                          SmsLogRow.kind == kind.value)
                                  .order_by(SmsLogRow.attempted_at.desc()).limit(1)).scalar_one_or_none()
            if row is None:
                return None
            return SmsLogEntry(log_id=row.log_id, job_event_id=row.job_event_id, kind=SmsKind(row.kind),
                               phone_number=self._cipher.decrypt(row.phone_enc),
                               status=SmsDeliveryStatus(row.status), attempted_at=row.attempted_at,
                               person_id=row.person_id, failure_reason=row.failure_reason)

    def delete_by_person(self, person_id: str) -> int:
        """사람의 발송 기록을 지우고 지운 수를 반환함."""
        with self._context.session() as session:
            return int(affected_rows(session.execute(delete(SmsLogRow).where(SmsLogRow.person_id == person_id))) or 0)
