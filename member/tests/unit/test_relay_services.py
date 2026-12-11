"""문자 중계 · 사건 중계 서비스 시험(가짜 포트)."""
from app.application.models.messaging import OutboxChannel, OutboxRecord
from app.application.services.context import MemberContext
from app.application.services.event_relay_service import EventRelayService
from app.application.services.sms_service import SmsService
from tests.fakes import NOW, FakeClock, FakeConfig, FakeGateway, FakeOutbox, FakeRandom, FakeSmsLogs, FakeUow


def _ctx(outbox, logs=None) -> MemberContext:
    return MemberContext(clock=FakeClock(), random=FakeRandom(), uow=FakeUow(), config=FakeConfig(), hasher=None,
                         couples=None, children=None, codes=None, devices=None, revocations=None, tokens=None,
                         consents=None, audits=None, rights=None, sms_logs=logs or FakeSmsLogs(), outbox=outbox,
                         processed=None)


def _job(event_id="j1", **payload):
    body = {"kind": "START_MESSAGE", "to_phone": "01011112222", "text": "번호를 등록해 주셨어요 123456",
            "person_id": "p1", **payload}
    return OutboxRecord(event_id, "StartMessageSms", NOW, OutboxChannel.DELIVERY_JOB, body)


def test_sms_success_logs_sent_and_clears_payload():
    """발송 성공이면 기록을 남기고 작업 실림(번호 · 문구)을 지움."""
    outbox, logs, gateway = FakeOutbox([_job()]), FakeSmsLogs(), FakeGateway(True)
    result = SmsService(_ctx(outbox, logs), gateway).relay_once()
    assert (result.processed, result.failed) == (1, 0)
    assert gateway.sent == [("01011112222", "번호를 등록해 주셨어요 123456")]
    assert outbox.cleared["j1"] is True
    assert logs.entries[0].status.value == "SENT"


def test_sms_failure_marks_failed_and_logs_not_received():
    """발송 실패는 '받지 못함'으로 기록하고 작업을 FAILED로 표시함."""
    outbox, logs = FakeOutbox([_job()]), FakeSmsLogs()
    result = SmsService(_ctx(outbox, logs), FakeGateway(False)).relay_once()
    assert (result.processed, result.failed) == (0, 1)
    assert outbox.failed[0][0] == "j1"
    assert logs.entries[0].status.value == "NOT_RECEIVED"


def test_sms_malformed_job_is_failed_without_sending():
    """번호나 문구가 없는 작업은 보내지 않고 실패 처리함."""
    outbox, gateway = FakeOutbox([_job(to_phone=None)]), FakeGateway()
    SmsService(_ctx(outbox), gateway).relay_once()
    assert gateway.sent == [] and outbox.failed


class FakePublisher:
    """발행 기록 가짜(실패 주입 가능)."""

    def __init__(self, fail=False):
        self.fail, self.published = fail, []

    def publish(self, event_type, body):
        """발행."""
        if self.fail:
            raise RuntimeError("down")
        self.published.append((event_type, body))


class FakeMeasure:
    """측정 기록 가짜."""

    def __init__(self):
        self.records = []

    def record(self, event_type, payload):
        """기록."""
        self.records.append(event_type)


def _event(event_id, channel, event_type):
    return OutboxRecord(event_id, event_type, NOW, channel, {"pseudonym_id": "ps_1"})


def test_event_relay_routes_by_channel():
    """서비스 사건은 주제로 발행하고 측정 사건은 지표로 기록함. 둘 다 SENT 처리."""
    outbox = FakeOutbox([_event("e1", OutboxChannel.SERVICE_EVENT, "CoupleProfileChanged"),
                         _event("e2", OutboxChannel.INNER_EVENT, "FirstLoginCompleted")])
    publisher, measure = FakePublisher(), FakeMeasure()
    result = EventRelayService(_ctx(outbox), publisher, measure).relay_once()
    assert result.processed == 2
    assert [p[0] for p in publisher.published] == ["CoupleProfileChanged"]
    assert measure.records == ["FirstLoginCompleted"]
    assert outbox.sent == ["e1", "e2"]


def test_event_relay_retries_then_fails_at_limit():
    """발행 실패는 재시도 표시하고, 시도가 한도(3)에 닿으면 FAILED로 바꿈."""
    record = _event("e1", OutboxChannel.SERVICE_EVENT, "CoupleConsentWithdrawn")
    outbox, service = FakeOutbox([record]), None
    service = EventRelayService(_ctx(outbox), FakePublisher(fail=True), FakeMeasure())
    service.relay_once()
    service.relay_once()
    assert outbox.retried == ["e1", "e1"] and not outbox.failed
    service.relay_once()
    assert outbox.failed[0][0] == "e1"
