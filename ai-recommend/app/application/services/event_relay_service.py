"""아웃박스 중계 흐름(PENDING 사건 → 사건 주제 발행 → 완료 · 실패 표시)."""
import logging

from app.application import config_keys
from app.application.models import AiRecommendError, OutboxChannel
from app.application.ports import ConfigPort, EventPublisherPort, OutboxPort, UnitOfWorkPort

logger = logging.getLogger(__name__)


class EventRelayService:
    """아웃박스의 E-7 · E-8 · E-9 · 측정 사건을 발행함(최소 한 번).

    꺼낸 행 잠금(SKIP LOCKED)이 의미를 가지도록 꺼내기 · 발행 · 표시를 한 트랜잭션에서 함
    (클래스 설계 생성자에 UnitOfWorkPort를 더함).
    """

    def __init__(self, outbox: OutboxPort, publisher: EventPublisherPort, config: ConfigPort,
                 uow: UnitOfWorkPort) -> None:
        self.outbox = outbox
        self.publisher = publisher
        self.config = config
        self.uow = uow

    def relay_pending(self, limit: int) -> int:
        """PENDING 사건을 최대 limit건 발행하고 발행 성공 수를 반환함.

        실패한 사건은 시도 수를 올리고, 최대 시도에 닿으면 FAILED로 바꿔 경보 대상이 되게 함(NFR-V06).
        """
        max_attempts = self._max_attempts()
        sent = []
        with self.uow.transaction():
            for record in self.outbox.fetch_pending(OutboxChannel.SERVICE_EVENT, limit):
                try:
                    self.publisher.publish(record)
                except AiRecommendError as error:
                    give_up = record.attempt_count + 1 >= max_attempts
                    logger.warning("사건 발행 실패 event_id=%s type=%s give_up=%s", record.event_id,
                                   record.event_type, give_up)
                    self.outbox.mark_failed(record.event_id, error.message, give_up)
                    continue
                sent.append(record.event_id)
            if sent:
                self.outbox.mark_sent(sent)
        return len(sent)

    def _max_attempts(self) -> int:
        """아웃박스 최대 발행 시도 수(설정 표)."""
        return self.config.get_snapshot([config_keys.OUTBOX_MAX_ATTEMPTS]).int_value(config_keys.OUTBOX_MAX_ATTEMPTS)
