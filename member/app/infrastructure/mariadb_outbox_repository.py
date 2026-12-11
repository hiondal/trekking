"""MariaDB 아웃박스 저장소 어댑터. sealed_fields에 적은 실림 칸 값은 칸 암호로 감싸 저장함."""
from datetime import datetime
from typing import Any

from sqlalchemy import select, update

from app.application.models.messaging import OutboxChannel, OutboxRecord, OutboxStatus
from app.application.ports import OutboxPort
from app.infrastructure.database import DbSessionContext
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.orm_models import OutboxRow

_SEAL_PREFIX = "enc:"  # 암호화된 값 표시. 평문 값이 이 접두어로 시작하는 일은 없음(번호 · 문구는 한글 또는 숫자 시작)


class MariaDbOutboxRepository(OutboxPort):
    """OutboxPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext, cipher: FieldCipher):
        self._context = context
        self._cipher = cipher

    def _seal(self, payload: dict[str, Any] | None, fields: tuple[str, ...]) -> dict[str, Any] | None:
        if payload is None:
            return None
        sealed = dict(payload)
        for name in fields:
            if isinstance(sealed.get(name), str):
                sealed[name] = _SEAL_PREFIX + self._cipher.encrypt_text(sealed[name])
        return sealed

    def _open(self, payload: dict[str, Any] | None) -> dict[str, Any] | None:
        if payload is None:
            return None
        return {k: (self._cipher.decrypt_text(v[len(_SEAL_PREFIX):])
                    if isinstance(v, str) and v.startswith(_SEAL_PREFIX) else v) for k, v in payload.items()}

    def add(self, record: OutboxRecord) -> None:
        """아웃박스 기록 1건을 PENDING으로 추가함."""
        with self._context.session() as session:
            session.add(OutboxRow(event_id=record.event_id, event_type=record.event_type,
                                  schema_version=record.schema_version, occurred_at=record.occurred_at,
                                  channel=record.channel.value,
                                  payload=self._seal(record.payload, record.sealed_fields),
                                  status=OutboxStatus.PENDING.value, attempt_count=0))
            session.flush()

    def fetch_pending(self, channels: list[OutboxChannel], limit: int) -> list[OutboxRecord]:
        """오래된 순으로 미처리 기록을 잠그고(SKIP LOCKED) 복호화해 반환함."""
        with self._context.session() as session:
            rows = session.execute(select(OutboxRow).where(
                OutboxRow.status == OutboxStatus.PENDING.value, OutboxRow.channel.in_([c.value for c in channels]))
                .order_by(OutboxRow.occurred_at, OutboxRow.event_id).limit(limit)
                .with_for_update(skip_locked=True)).scalars().all()
            return [OutboxRecord(event_id=r.event_id, event_type=r.event_type, occurred_at=r.occurred_at,
                                 channel=OutboxChannel(r.channel), payload=self._open(r.payload),
                                 schema_version=r.schema_version, status=OutboxStatus(r.status),
                                 attempt_count=r.attempt_count) for r in rows]

    def mark_sent(self, event_id: str, sent_at: datetime, clear_payload: bool) -> None:
        """SENT로 표시함. clear_payload면 실림(시작번호 등 비밀)을 지움."""
        values: dict[str, Any] = {"status": OutboxStatus.SENT.value, "sent_at": sent_at,
                                  "attempt_count": OutboxRow.attempt_count + 1}
        if clear_payload:
            values["payload"] = None
        with self._context.session() as session:
            session.execute(update(OutboxRow).where(OutboxRow.event_id == event_id).values(**values))

    def mark_retry(self, event_id: str, error: str) -> None:
        """시도 횟수를 올리고 사유를 적되 PENDING으로 둠."""
        with self._context.session() as session:
            session.execute(update(OutboxRow).where(OutboxRow.event_id == event_id).values(
                attempt_count=OutboxRow.attempt_count + 1, last_error=error[:500]))

    def mark_failed(self, event_id: str, error: str) -> None:
        """시도 횟수를 올리고 FAILED로 표시함. 실림은 원인 조사를 위해 남김(보관 기간 뒤 정리)."""
        with self._context.session() as session:
            session.execute(update(OutboxRow).where(OutboxRow.event_id == event_id).values(
                status=OutboxStatus.FAILED.value, attempt_count=OutboxRow.attempt_count + 1,
                last_error=error[:500]))
