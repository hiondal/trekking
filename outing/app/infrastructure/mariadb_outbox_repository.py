"""아웃박스 저장소 + 화면 알림 조회(DELIVERY_JOB 읽기)."""

from datetime import datetime
from typing import Any

from sqlalchemy import bindparam, text

from app.application.models.common import OutboxChannel, OutboxRecord, OutboxStatus
from app.application.ports import NotificationFeedPort, OutboxPort
from app.infrastructure.mariadb_unit_of_work import (
    MariaDbUnitOfWork,
    from_db_required,
    json_dump,
    json_load,
    to_db,
)


class MariaDbOutboxRepository(OutboxPort, NotificationFeedPort):
    """outbox 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def append(self, record: OutboxRecord) -> None:
        """한 줄 추가."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "INSERT INTO outbox (event_id, event_type, schema_version, occurred_at, channel, payload, status) "
                    "VALUES (:e, :t, :v, :o, :c, :p, 'PENDING')"
                ),
                {
                    "e": record.event_id,
                    "t": record.event_type,
                    "v": record.schema_version,
                    "o": to_db(record.occurred_at),
                    "c": record.channel.value,
                    "p": json_dump(record.payload),
                },
            )

    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        """PENDING 줄을 잠가 가져옴."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT event_id, event_type, schema_version, occurred_at, channel, payload, status, attempt_count "
                    "FROM outbox WHERE channel = :c AND status = 'PENDING' ORDER BY occurred_at LIMIT :limit "
                    "FOR UPDATE SKIP LOCKED"
                ),
                {"c": channel.value, "limit": limit},
            ).fetchall()
        return [
            OutboxRecord(
                r[0],
                r[1],
                OutboxChannel(r[4]),
                from_db_required(r[3]),
                dict(json_load(r[5]) or {}),
                int(r[2]),
                OutboxStatus(r[6]),
                int(r[7]),
            )
            for r in rows
        ]

    def mark_sent(self, event_id: str, sent_at: datetime) -> None:
        """보냄 표시."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "UPDATE outbox SET status = 'SENT', sent_at = :t, attempt_count = attempt_count + 1 "
                    "WHERE event_id = :e"
                ),
                {"t": to_db(sent_at), "e": event_id},
            )

    def mark_failed(self, event_id: str, error: str, final: bool) -> None:
        """실패 기록."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "UPDATE outbox SET attempt_count = attempt_count + 1, last_error = :err, "
                    "status = CASE WHEN :final THEN 'FAILED' ELSE status END, "
                    "sent_at = CASE WHEN :final THEN UTC_TIMESTAMP(3) ELSE sent_at END WHERE event_id = :e"
                ),
                {"err": error, "final": final, "e": event_id},
            )

    def count(self, event_type: str, payload_filter: dict[str, str] | None = None) -> int:
        """사건 종류별 줄 수."""
        sql = "SELECT COUNT(*) FROM outbox WHERE event_type = :t"
        params: dict[str, Any] = {"t": event_type}
        for index, (key, value) in enumerate((payload_filter or {}).items()):
            sql += f" AND JSON_VALUE(payload, :path{index}) = :val{index}"
            params[f"path{index}"] = f"$.{key}"
            params[f"val{index}"] = value
        with self._uow.connection() as conn:
            return int(conn.execute(text(sql), params).scalar_one())

    def list_for(
        self, outing_id: str, person_id: str, types: list[str], after: tuple[datetime, str] | None, limit: int
    ) -> list[dict[str, Any]]:
        """받는 사람 기준 화면 알림."""
        sql = (
            "SELECT event_id, occurred_at, payload FROM outbox WHERE channel = 'DELIVERY_JOB' "
            "AND JSON_VALUE(payload, '$.outing_id') = :o AND JSON_VALUE(payload, '$.recipient_person_id') = :p "
            "AND JSON_VALUE(payload, '$.notification_type') IN :types"
        )
        params: dict[str, Any] = {"o": outing_id, "p": person_id, "types": types, "limit": limit}
        if after is not None:
            sql += " AND (occurred_at > :at OR (occurred_at = :at AND event_id > :eid))"
            params["at"] = to_db(after[0])
            params["eid"] = after[1]
        sql += " ORDER BY occurred_at, event_id LIMIT :limit"
        stmt = text(sql).bindparams(bindparam("types", expanding=True))
        with self._uow.connection() as conn:
            rows = conn.execute(stmt, params).fetchall()
        return [
            {"event_id": r[0], "occurred_at": from_db_required(r[1]), "payload": json_load(r[2]) or {}} for r in rows
        ]

    def record_receipt(self, notification_id: str, person_id: str, received_at: datetime) -> bool:
        """받은 시각 기록."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "UPDATE outbox SET received_at = :t WHERE notification_id = :n "
                    "AND JSON_VALUE(payload, '$.recipient_person_id') = :p"
                ),
                {"t": to_db(received_at), "n": notification_id, "p": person_id},
            )
        return result.rowcount > 0
