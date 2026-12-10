"""보관 기간 정리 흐름(DA-6, 매일 밤 정기 작업)."""
from app.application import config_keys
from app.application.models import RetentionPolicy
from app.application.ports import ClockPort, ConfigPort, RetentionPort


class RetentionCleanupService:
    """설정 표의 보관 기간으로 기한 지난 행을 RetentionPort에 지우게 함."""

    def __init__(self, retention: RetentionPort, config: ConfigPort, clock: ClockPort) -> None:
        self.retention = retention
        self.config = config
        self.clock = clock

    def purge(self) -> dict[str, int]:
        """기한 지난 행을 지우고 표별 삭제 건수를 반환함."""
        return self.retention.purge_expired(self.clock.now(), self._load_policy())

    def _load_policy(self) -> RetentionPolicy:
        """설정 표에서 보관 기간을 읽음."""
        snap = self.config.get_snapshot(config_keys.RETENTION_KEYS)
        return RetentionPolicy(
            consent_withdrawal_days=snap.int_value(config_keys.RETENTION_CONSENT_WITHDRAWAL_DAYS),
            llm_usage_months=snap.int_value(config_keys.RETENTION_LLM_USAGE_MONTHS),
            outbox_sent_days=snap.int_value(config_keys.RETENTION_OUTBOX_SENT_DAYS),
            outbox_failed_days=snap.int_value(config_keys.RETENTION_OUTBOX_FAILED_DAYS),
            processed_event_days=snap.int_value(config_keys.RETENTION_PROCESSED_EVENT_DAYS))
