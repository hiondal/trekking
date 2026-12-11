"""서비스 단위 시험용 메모리 가짜 포트(덕 타이핑)."""
from contextlib import contextmanager
from datetime import UTC, datetime

from app.application.models.messaging import OutboxStatus, SmsSendResult
from app.application.models.policy import ConfigSnapshot

NOW = datetime(2026, 12, 11, 1, 0, tzinfo=UTC)
CONFIG = {
    "service.utc_offset_hours": "9", "couple.member_count": "2", "verification.code_length": "6",
    "verification.ttl_minutes": "10", "verification.max_failures": "3", "verification.lock_minutes": "10",
    "start_code.length": "6", "start_code.ttl_hours": "168", "start_code.max_failures": "5",
    "start_code.lock_minutes": "10", "child_device.code_ttl_minutes": "10", "resend.daily_limit": "3",
    "child_link.ttl_hours": "72", "pending.delete_after_days": "7", "pending.notice_before_hours": "24",
    "pin.consecutive_limit": "5", "pin.lock_minutes": "10", "pin.total_lock_steps": "10:60",
    "token.access_ttl_seconds": "900", "token.refresh_ttl_days": "30", "token.setup_ttl_seconds": "1800",
    "token.operator_ttl_seconds": "3600", "operator.login_max_failures": "5", "operator.login_lock_minutes": "10",
    "rights.due_days": "10", "rights.imminent_days": "7", "outbox.max_attempts": "3", "outbox.batch_size": "50",
    "consent.required_types": "PERSONAL_INFO,FITNESS_INFO", "consent.optional_types": "OPTIONAL,LOCATION",
    "visibility.start_notice_item": "OUTING_FINISHED", "visibility.always_hidden_notice": "a|b",
    "nickname.candidates": "가,나", "retention.codes_days": "1", "retention.sms_log_days": "90",
    "retention.outbox_sent_days": "7", "retention.outbox_failed_days": "30", "retention.processed_event_days": "14",
    "text.app_name": "앱", "text.finish.completed": "끝까지 걸으셨어요.", "text.finish.partial": "여기까지 걸으셨어요.",
    "text.finish.rest_count": "쉼 {rest_count}번.", "text.finish.parent_separator": ", ",
    "sms.template.FINISH_NOTICE": "[{app_name}] {parents}께서 마치셨어요. {details}",
}


class FakeClock:
    """고정 시각 시계."""

    def now(self):
        """고정 시각 반환."""
        return NOW


class FakeRandom:
    """순번 ID 난수."""

    def __init__(self):
        self.n = 0

    def new_id(self):
        """순번 ID."""
        self.n += 1
        return f"id-{self.n}"


class FakeUow:
    """트랜잭션 시작 횟수를 세는 가짜."""

    def __init__(self):
        self.entered = 0

    @contextmanager
    def transaction(self):
        """문맥."""
        self.entered += 1
        yield


class FakeConfig:
    """설정 값 가짜."""

    def get_snapshot(self):
        """스냅샷."""
        return ConfigSnapshot(values=dict(CONFIG))


class FakeOutbox:
    """아웃박스 가짜: 상태 전이를 기록함."""

    def __init__(self, records=()):
        self.records = {r.event_id: r for r in records}
        self.added, self.sent, self.failed, self.retried = [], [], [], []
        self.cleared = {}

    def add(self, record):
        """적재."""
        self.added.append(record)

    def fetch_pending(self, channels, limit):
        """대기 건 반환."""
        return [r for r in self.records.values() if r.channel in channels and r.status == OutboxStatus.PENDING][:limit]

    def mark_sent(self, event_id, sent_at, clear_payload):
        """발송 표시."""
        self.sent.append(event_id)
        self.cleared[event_id] = clear_payload
        self.records[event_id].status = OutboxStatus.SENT

    def mark_retry(self, event_id, error):
        """재시도 표시."""
        self.retried.append(event_id)
        self.records[event_id].attempt_count += 1

    def mark_failed(self, event_id, error):
        """실패 표시."""
        self.failed.append((event_id, error))
        self.records[event_id].status = OutboxStatus.FAILED


class FakeSmsLogs:
    """문자 기록 가짜."""

    def __init__(self):
        self.entries = []

    def add(self, entry):
        """기록."""
        self.entries.append(entry)


class FakeGateway:
    """발송 결과를 정해 두는 가짜 게이트웨이."""

    def __init__(self, success=True):
        self.success, self.sent = success, []

    def send(self, to_phone, text):
        """발송 기록."""
        self.sent.append((to_phone, text))
        return SmsSendResult(success=self.success, failure_reason=None if self.success else "boom")
