"""OutboxPort · ProcessedEventPort 구현(outbox · processed_event 표)."""
import json
from uuid import UUID

from sqlalchemy import bindparam, text

from app.application.models import OutboxChannel, OutboxRecord, OutboxStatus
from app.application.ports import OutboxPort, ProcessedEventPort
from app.infrastructure.mariadb_unit_of_work import SessionFactory, from_db_time, to_db_time

_ERROR_LIMIT = 500  # outbox.last_error 칸 길이


class MariaDbOutboxRepository(OutboxPort):
    """업무 저장과 같은 트랜잭션으로 사건을 적고, 중계 작업자가 꺼내 발행함."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def append(self, record: OutboxRecord) -> None:
        """사건 1건 적기(event_id 중복이면 무시)."""
        with self._session_factory() as conn:
            conn.execute(text(
                "INSERT IGNORE INTO outbox (event_id, event_type, schema_version, occurred_at, channel, payload,"
                " status, attempt_count) VALUES (:id, :t, :v, :at, :ch, :p, :st, :n)"),
                {"id": str(record.event_id), "t": record.event_type, "v": record.schema_version,
                 "at": to_db_time(record.occurred_at), "ch": record.channel.value,
                 "p": json.dumps(record.payload, ensure_ascii=False, default=str), "st": record.status.value,
                 "n": record.attempt_count})

    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        """PENDING을 발생 순 최대 limit건 꺼내고 잠금(FOR UPDATE SKIP LOCKED, 중계기 여러 개 안전)."""
        with self._session_factory() as conn:
            rows = conn.execute(text(
                "SELECT event_id, event_type, schema_version, occurred_at, channel, payload, status, attempt_count"
                " FROM outbox WHERE channel = :ch AND status = 'PENDING' ORDER BY occurred_at LIMIT :n"
                " FOR UPDATE SKIP LOCKED"), {"ch": channel.value, "n": limit}).all()
        records = []
        for row in rows:
            payload = json.loads(row.payload) if isinstance(row.payload, str) else (row.payload or {})
            occurred = from_db_time(row.occurred_at)
            if occurred is None:
                continue
            records.append(OutboxRecord(
                event_id=UUID(row.event_id), event_type=row.event_type, schema_version=row.schema_version,
                occurred_at=occurred, channel=OutboxChannel(row.channel), payload=payload,
                status=OutboxStatus(row.status), attempt_count=row.attempt_count))
        return records

    def mark_sent(self, event_ids: list[UUID], clear_payload: bool = False) -> None:
        """발행 완료 표시. clear_payload면 본문을 비움."""
        if not event_ids:
            return
        payload_sql = ", payload = NULL" if clear_payload else ""
        statement = text(f"UPDATE outbox SET status = 'SENT', sent_at = UTC_TIMESTAMP(6),"
                         f" attempt_count = attempt_count + 1{payload_sql} WHERE event_id IN :ids").bindparams(
            bindparam("ids", expanding=True))
        with self._session_factory() as conn:
            conn.execute(statement, {"ids": [str(event_id) for event_id in event_ids]})

    def mark_failed(self, event_id: UUID, reason: str, give_up: bool) -> None:
        """실패 기록. give_up이면 FAILED로 바꿔 더 꺼내지 않음."""
        with self._session_factory() as conn:
            conn.execute(text(
                "UPDATE outbox SET attempt_count = attempt_count + 1, last_error = :e,"
                " status = IF(:g, 'FAILED', status) WHERE event_id = :id"),
                {"e": reason[:_ERROR_LIMIT], "g": give_up, "id": str(event_id)})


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
