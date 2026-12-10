"""아웃박스 중계: 서비스 간 사건 발행 · 안쪽 사건 소비 분배(최소 한 번 전달)."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.application.models.common import DependencyUnavailableError, OutboxChannel
from app.application.ports import ClockPort, ConfigPort, EventPublisherPort, OutboxPort, UnitOfWorkPort
from app.application.services import config_keys as ck

logger = logging.getLogger(__name__)


@dataclass
class EventRelayService:
    """SERVICE_EVENT 줄을 잠가 가져와 사건 주제에 발행하고 보냄 표시."""

    uow: UnitOfWorkPort
    outbox: OutboxPort
    publisher: EventPublisherPort
    config: ConfigPort
    clock: ClockPort

    def run_once(self, limit: int) -> int:
        """한 번 중계, 처리 수 반환. 발행 실패는 횟수만 늘려 다음에 다시 보냄."""
        max_attempts = self.config.get_snapshot([ck.OUTBOX_MAX_ATTEMPTS]).int_value(ck.OUTBOX_MAX_ATTEMPTS)
        with self.uow.transaction():
            records = self.outbox.fetch_pending(OutboxChannel.SERVICE_EVENT, limit)
            for record in records:
                try:
                    self.publisher.publish(record)
                except DependencyUnavailableError as exc:
                    final = record.attempt_count + 1 >= max_attempts
                    self.outbox.mark_failed(record.event_id, str(exc)[:500], final=final)
                    logger.warning("publish failed event_id=%s final=%s", record.event_id, final)
                    continue
                self.outbox.mark_sent(record.event_id, self.clock.now())
        return len(records)


@dataclass
class InnerEventDispatcher:
    """INNER_EVENT 줄을 사건 종류별 처리기에 넘김. 처리기는 자기 트랜잭션에서 processed_event로 멱등 소비."""

    uow: UnitOfWorkPort
    outbox: OutboxPort
    clock: ClockPort
    handlers: dict[str, Callable[[dict[str, Any]], bool]] = field(default_factory=dict)

    def run_once(self, limit: int) -> int:
        """한 번 분배, 처리 수 반환. 처리 실패 줄은 다음 차례에 다시 시도."""
        with self.uow.transaction():
            records = self.outbox.fetch_pending(OutboxChannel.INNER_EVENT, limit)
            for record in records:
                handler = self.handlers.get(record.event_type)
                if handler is None:
                    self.outbox.mark_failed(record.event_id, f"no handler for {record.event_type}", final=True)
                    continue
                try:
                    handler(record.envelope())
                except Exception as exc:  # noqa: BLE001 - 처리기 실패는 줄 단위로 격리
                    logger.exception("inner event failed event_id=%s", record.event_id)
                    self.outbox.mark_failed(record.event_id, str(exc)[:500], final=False)
                    continue
                self.outbox.mark_sent(record.event_id, self.clock.now())
        return len(records)
