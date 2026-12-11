"""표준 보관 기간 정리(아웃박스 · 처리한 사건 · 끝난 예약)."""

from dataclasses import dataclass

from app.application.models.common import RetentionPolicy
from app.application.ports import ClockPort, ConfigPort, RetentionPort
from app.application.services import config_keys as ck


@dataclass
class RetentionCleanupService:
    """보관 기간이 지난 운영 줄 삭제."""

    retention: RetentionPort
    config: ConfigPort
    clock: ClockPort

    def run_once(self) -> dict[str, int]:
        """설정 표 보관 일수로 한 번 정리, 표별 지운 수 반환."""
        snap = self.config.get_snapshot(
            [
                ck.OUTBOX_SENT_RETENTION_DAYS,
                ck.OUTBOX_FAILED_RETENTION_DAYS,
                ck.PROCESSED_EVENT_RETENTION_DAYS,
                ck.SCHEDULE_CLOSED_RETENTION_DAYS,
            ]
        )
        policy = RetentionPolicy(
            outbox_sent_days=snap.int_value(ck.OUTBOX_SENT_RETENTION_DAYS),
            outbox_failed_days=snap.int_value(ck.OUTBOX_FAILED_RETENTION_DAYS),
            processed_event_days=snap.int_value(ck.PROCESSED_EVENT_RETENTION_DAYS),
            schedule_closed_days=snap.int_value(ck.SCHEDULE_CLOSED_RETENTION_DAYS),
        )
        return self.retention.purge_expired(self.clock.now(), policy)
