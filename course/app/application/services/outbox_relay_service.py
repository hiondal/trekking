"""아웃박스 전달 서비스: SERVICE_EVENT는 사건 주제로 발행, INNER_EVENT는 묶음 발행으로 처리함."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.application.models.common import DependencyUnavailableError
from app.application.models.records import OutboxRecord
from app.application.ports import ClockPort, ConfigPort, EventPublisherPort, OutboxPort, UnitOfWorkPort
from app.application.services.bundle_service import BundleOversizeError, BundleService
from app.application.services.common import iso
from app.application.services.policy import load_policy
from app.domain.enums import OutboxChannel

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RelaySummary:
    """한 번 돌린 결과(보냄 · 실패 수)."""

    sent: int
    failed: int


def envelope(record: OutboxRecord) -> dict[str, object]:
    """아웃박스 한 줄 → 사건 봉투(EventEnvelope + 실림 칸을 같은 높이로 펼침)."""
    body: dict[str, object] = {
        "event_id": record.event_id,
        "event_type": record.event_type,
        "schema_version": record.schema_version,
        "occurred_at": iso(record.occurred_at),
    }
    body.update(record.payload or {})
    return body


class OutboxRelayService:
    """아웃박스를 읽어 보냄. 성공한 줄만 SENT로 표시(실패는 시도 횟수 +1, 최대 시도 뒤 FAILED)."""

    def __init__(
        self,
        outbox: OutboxPort,
        publisher: EventPublisherPort,
        bundles: BundleService,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._outbox, self._publisher, self._bundles = outbox, publisher, bundles
        self._uow, self._clock, self._config = uow, clock, config

    def _handle_inner(self, record: OutboxRecord) -> None:
        payload = record.payload or {}
        if record.event_type == "CourseChanged":
            self._bundles.publish_course(str(payload["course_id"]))
        elif record.event_type == "ConfigChanged":
            self._bundles.publish_config()
        else:
            raise ValueError(f"모르는 안쪽 사건: {record.event_type}")

    def run_once(self, channel: OutboxChannel) -> RelaySummary:
        """한 경로의 보낼 차례 줄을 처리함(설정 outbox_batch_size개까지).

        방법: 줄마다 잠금 → 처리 → 표시를 한 트랜잭션으로 해 다른 작업자와 겹치지 않게 함.
        안쪽 사건(묶음 발행)은 자기 트랜잭션을 따로 열므로 잠금 트랜잭션 밖에서 처리하고 결과만 표시함.
        """
        policy = load_policy(self._config)
        batch = int(policy.value("outbox_batch_size"))
        max_attempts = int(policy.value("outbox_max_attempts"))
        with self._uow.transaction():
            records = self._outbox.fetch_pending(channel, batch)
        sent = failed = 0
        for record in records:
            try:
                if channel == OutboxChannel.SERVICE_EVENT:
                    self._publisher.publish(record.event_type, envelope(record))
                else:
                    self._handle_inner(record)
            except (DependencyUnavailableError, BundleOversizeError, ValueError, KeyError) as exc:
                failed += 1
                logger.warning("아웃박스 처리 실패(%s %s): %s", record.event_type, record.event_id, exc)
                with self._uow.transaction():
                    self._outbox.mark_failed(record.event_id, str(exc)[:500], max_attempts)
                continue
            with self._uow.transaction():
                self._outbox.mark_sent(record.event_id, self._clock.now())
            sent += 1
        return RelaySummary(sent, failed)
