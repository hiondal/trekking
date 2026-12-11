"""사건 중계 서비스: 서비스 간 사건(SERVICE_EVENT)은 주제로 발행하고 측정 사건(INNER_EVENT)은 지표로 기록함."""
import logging

from app.application.models.messaging import OutboxChannel, OutboxRecord, RelayResult, envelope
from app.application.ports import EventPublisherPort, MeasurementPort
from app.application.services.context import MemberContext

logger = logging.getLogger(__name__)


class EventRelayService:
    """아웃박스를 읽어 사건을 보내는 중계. 최소 한 번 전달이며 받는 쪽이 사건 번호로 중복을 걸러냄."""

    def __init__(self, ctx: MemberContext, publisher: EventPublisherPort, measurements: MeasurementPort):
        self.ctx = ctx
        self.publisher = publisher
        self.measurements = measurements

    def relay_once(self) -> RelayResult:
        """미발행 사건을 한 묶음 읽어 사건마다 보냄. 실패는 시도 횟수를 올려 다음 주기에 다시 보내고 한도를 넘으면 FAILED."""
        processed = failed = 0
        with self.ctx.uow.transaction():
            policy = self.ctx.policy()
            records = self.ctx.outbox.fetch_pending([OutboxChannel.SERVICE_EVENT, OutboxChannel.INNER_EVENT],
                                                    policy.outbox_batch_size)
            for record in records:
                try:
                    self._deliver(record)
                except Exception as error:  # noqa: BLE001 - 어떤 전송 오류든 재시도 대상으로 다룸
                    failed += 1
                    reason = f"{type(error).__name__}: {error}"
                    logger.warning("사건 전송 실패 type=%s attempt=%s", record.event_type, record.attempt_count + 1)
                    if record.attempt_count + 1 >= policy.outbox_max_attempts:
                        self.ctx.outbox.mark_failed(record.event_id, reason)
                    else:
                        self.ctx.outbox.mark_retry(record.event_id, reason)
                    continue
                self.ctx.outbox.mark_sent(record.event_id, self.ctx.clock.now(), clear_payload=False)
                processed += 1
        return RelayResult(processed=processed, failed=failed)

    def _deliver(self, record: OutboxRecord) -> None:
        if record.channel == OutboxChannel.INNER_EVENT:
            self.measurements.record(record.event_type, record.payload or {})
        else:
            self.publisher.publish(record.event_type, envelope(record))
