"""아웃박스 · 처리한 사건 · 운영자 조작 기록 · 보관 기간 정리(outbox · processed_event · operation_log 외 표)."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.application.models.records import CleanupResult, OperationEntry, OutboxRecord, RetentionPolicy
from app.application.ports import OperationLogPort, OutboxPort, ProcessedEventPort, RetentionPort
from app.domain.enums import OutboxChannel
from app.infrastructure.database import SqlRepository, from_db_required, json_dump, json_load, to_db


class MariaDbOutbox(SqlRepository, OutboxPort):
    """OutboxPort 구현. 업무 저장과 같은 트랜잭션으로 적고, 여러 작업자가 겹치지 않게 SKIP LOCKED로 읽음."""

    def append(self, record: OutboxRecord) -> None:
        """아웃박스에 PENDING 한 줄을 적음."""
        self._exec(
            "INSERT INTO outbox (event_id, event_type, schema_version, occurred_at, channel, payload) "
            "VALUES (:id, :t, :v, :at, :c, :p)",
            {
                "id": record.event_id,
                "t": record.event_type,
                "v": record.schema_version,
                "at": to_db(record.occurred_at),
                "c": record.channel.value,
                "p": json_dump(record.payload) if record.payload is not None else None,
            },
        )

    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        """보낼 차례인 줄을 잠그고 읽음(다른 작업자가 잡은 줄은 건너뜀). 오래된 순."""
        rows = self._rows(
            "SELECT event_id, event_type, schema_version, occurred_at, channel, payload, attempt_count FROM outbox "
            "WHERE channel = :c AND status = 'PENDING' ORDER BY occurred_at, event_id LIMIT :n FOR UPDATE SKIP LOCKED",
            {"c": channel.value, "n": limit},
        )
        return [
            OutboxRecord(
                event_id=r["event_id"],
                event_type=r["event_type"],
                schema_version=r["schema_version"],
                occurred_at=from_db_required(r["occurred_at"]),
                channel=OutboxChannel(r["channel"]),
                payload=json_load(r["payload"]),
                attempt_count=r["attempt_count"],
            )
            for r in rows
        ]

    def mark_sent(self, event_id: str, sent_at: datetime) -> None:
        """보냄으로 표시함."""
        self._exec(
            "UPDATE outbox SET status = 'SENT', sent_at = :at WHERE event_id = :id",
            {"at": to_db(sent_at), "id": event_id},
        )

    def mark_failed(self, event_id: str, error: str, max_attempts: int) -> None:
        """시도 횟수 +1 · 마지막 오류를 적음. 최대 시도에 닿으면 FAILED로 둠."""
        self._exec(
            "UPDATE outbox SET status = IF(attempt_count + 1 >= :m, 'FAILED', 'PENDING'), "
            "attempt_count = attempt_count + 1, last_error = :e WHERE event_id = :id",
            {"m": max_attempts, "e": error[:500], "id": event_id},
        )


class MariaDbProcessedEvent(SqlRepository, ProcessedEventPort):
    """ProcessedEventPort 구현(멱등 소비 · 쉼터 제보 번호 멱등)."""

    def try_mark(self, event_id: str, event_type: str) -> bool:
        """처음 보는 사건이면 기록하고 True, 이미 처리했으면 False."""
        result = self._exec(
            "INSERT IGNORE INTO processed_event (event_id, event_type) VALUES (:id, :t)",
            {"id": event_id, "t": event_type},
        )
        return result.rowcount == 1


class MariaDbOperationLog(SqlRepository, OperationLogPort):
    """OperationLogPort 구현(덧붙이기만)."""

    def append(self, entry: OperationEntry) -> None:
        """조작 기록 한 줄을 덧붙임."""
        self._exec(
            "INSERT INTO operation_log (operator_id, action, target_id, detail, occurred_at) "
            "VALUES (:o, :a, :t, :d, :at)",
            {
                "o": entry.operator_id,
                "a": entry.action,
                "t": entry.target_id,
                "d": json_dump(entry.detail),
                "at": to_db(entry.occurred_at),
            },
        )


class MariaDbRetention(SqlRepository, RetentionPort):
    """RetentionPort 구현. 보관 기간(설정 표)이 지난 행만 지움."""

    def cleanup(self, policy: RetentionPolicy, now: datetime) -> CleanupResult:
        """보관 기간이 지난 행을 지움. 반환값: 표별 지운 행 수."""

        def before(days: int) -> datetime | None:
            return to_db(now - timedelta(days=days))

        jobs = [
            (
                "shelter_report_group",
                "DELETE FROM shelter_report_group WHERE resolved_at IS NOT NULL AND resolved_at < :t",
                policy.report_group_days,
            ),
            ("daily_shelter_check", "DELETE FROM daily_shelter_check WHERE created_at < :t", policy.daily_check_days),
            (
                "manual_control_check",
                "DELETE FROM manual_control_check WHERE created_at < :t",
                policy.manual_check_days,
            ),
            ("operation_log", "DELETE FROM operation_log WHERE occurred_at < :t", policy.operation_log_days),
            ("outbox", "DELETE FROM outbox WHERE status = 'SENT' AND sent_at < :t", policy.outbox_sent_days),
            ("processed_event", "DELETE FROM processed_event WHERE processed_at < :t", policy.processed_event_days),
        ]
        deleted = {table: int(self._exec(sql, {"t": before(days)}).rowcount) for table, sql, days in jobs}
        return CleanupResult(deleted)
