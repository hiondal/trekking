"""MariaDB 동의 판 · 동의 기록 저장소 어댑터(기록은 추가 전용, 기록 주체는 암호화)."""
from datetime import datetime

from sqlalchemy import func, select

from app.application.ports import ConsentRepositoryPort
from app.domain.entities import ConsentRecord, ConsentTerms
from app.domain.enums import (
    ConsentRecordKind,
    ConsentRecordStatus,
    ConsentType,
    VisibilityItem,
)
from app.infrastructure.database import DbSessionContext
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.orm_models import ConsentRecordRow, ConsentTermsRow


class MariaDbConsentRepository(ConsentRepositoryPort):
    """ConsentRepositoryPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext, cipher: FieldCipher):
        self._context = context
        self._cipher = cipher

    def current_terms(self, types: list[ConsentType], now: datetime) -> list[ConsentTerms]:
        """종류별로 시행 시각이 지난 판 중 가장 늦은 판을 반환함."""
        if not types:
            return []
        values = [t.value for t in types]
        with self._context.session() as session:
            latest = select(ConsentTermsRow.consent_type, func.max(ConsentTermsRow.effective_at).label("eff")).where(
                ConsentTermsRow.consent_type.in_(values), ConsentTermsRow.effective_at <= now
            ).group_by(ConsentTermsRow.consent_type).subquery()
            rows = session.execute(select(ConsentTermsRow).join(
                latest, (ConsentTermsRow.consent_type == latest.c.consent_type)
                & (ConsentTermsRow.effective_at == latest.c.eff)).order_by(ConsentTermsRow.consent_type)
            ).scalars().all()
            order = {v: i for i, v in enumerate(values)}
            terms = [ConsentTerms(consent_type=ConsentType(r.consent_type), version=r.version, title=r.title,
                                  summary=r.summary, effective_at=r.effective_at, document_url=r.document_url)
                     for r in rows]
            return sorted(terms, key=lambda t: order[t.consent_type.value])

    def add_record(self, record: ConsentRecord) -> None:
        """동의 기록 1건을 추가함."""
        with self._context.session() as session:
            session.add(ConsentRecordRow(
                record_id=record.record_id, person_id=record.person_id, kind=record.kind.value,
                consent_type=record.consent_type.value if record.consent_type else None, version=record.version,
                child_id=record.child_id, item=record.item.value if record.item else None,
                status=record.status.value, recorded_at=record.recorded_at,
                recorded_by_enc=self._cipher.encrypt(record.recorded_by)))
            session.flush()

    def _record(self, row: ConsentRecordRow) -> ConsentRecord:
        return ConsentRecord(
            record_id=row.record_id, person_id=row.person_id, kind=ConsentRecordKind(row.kind),
            status=ConsentRecordStatus(row.status), recorded_at=row.recorded_at,
            recorded_by=self._cipher.decrypt(row.recorded_by_enc),
            consent_type=ConsentType(row.consent_type) if row.consent_type else None, version=row.version,
            child_id=row.child_id, item=VisibilityItem(row.item) if row.item else None)

    def list_records(self, person_id: str, kind: ConsentRecordKind | None = None) -> list[ConsentRecord]:
        """사람의 동의 기록을 기록 시각 순으로 반환함."""
        with self._context.session() as session:
            statement = select(ConsentRecordRow).where(ConsentRecordRow.person_id == person_id)
            if kind is not None:
                statement = statement.where(ConsentRecordRow.kind == kind.value)
            rows = session.execute(statement.order_by(ConsentRecordRow.recorded_at,
                                                      ConsentRecordRow.record_id)).scalars().all()
            return [self._record(r) for r in rows]

    def latest_status(self, person_id: str, consent_type: ConsentType) -> ConsentRecordStatus | None:
        """가장 최근 약관 동의 기록의 상태를 반환함. 기록이 없으면 None."""
        with self._context.session() as session:
            status = session.execute(select(ConsentRecordRow.status).where(
                ConsentRecordRow.person_id == person_id, ConsentRecordRow.kind == ConsentRecordKind.TERMS.value,
                ConsentRecordRow.consent_type == consent_type.value)
                .order_by(ConsentRecordRow.recorded_at.desc()).limit(1)).scalar_one_or_none()
            return ConsentRecordStatus(status) if status else None
