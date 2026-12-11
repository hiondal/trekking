"""대기열 소비: 위치 대기열 · 구독 대기열(E-2). 저장 · 처리에 성공한 메시지만 삭제(최소 한 번 전달 + 멱등 저장)."""

import logging
from dataclasses import dataclass
from typing import Any

from app.application.models.common import MalformedMessageError
from app.application.models.events import COUPLE_CONSENT_WITHDRAWN
from app.application.ports import ConfigPort, LocationQueuePort, SubscriptionQueuePort
from app.application.services import config_keys as ck
from app.application.services.walk.location_services import LocationSaveService
from app.application.services.walk.withdrawal_services import ConsentWithdrawnHandler

logger = logging.getLogger(__name__)

UNPARSABLE_MARK = "_unparsable"


@dataclass
class LocationQueueConsumer:
    """위치 대기열에서 묶음을 꺼내 저장. 저장 실패 메시지는 삭제하지 않아 가시성 제한 뒤 다시 받음."""

    queue: LocationQueuePort
    saver: LocationSaveService
    config: ConfigPort

    def run_once(self) -> int:
        """한 번 꺼내 처리, 저장에 성공해 삭제한 메시지 수 반환."""
        snap = self.config.get_snapshot([ck.WORKER_BATCH_SIZE, ck.QUEUE_WAIT_SECONDS])
        messages = self.queue.receive(snap.int_value(ck.WORKER_BATCH_SIZE), snap.int_value(ck.QUEUE_WAIT_SECONDS))
        done = 0
        for receipt, body in messages:
            if UNPARSABLE_MARK in body:
                logger.error("location message unparsable, left for dead letter queue")
                continue
            try:
                self.saver.save_batch(body)
            except MalformedMessageError as exc:
                # 다시 받아도 같은 메시지: 삭제하지 않고 거절(재전달 한도 뒤 DLQ). 작업자는 다음 메시지로 계속
                logger.error("location message rejected (malformed): %s", exc)
                continue
            except Exception:  # noqa: BLE001 - 한 메시지 실패가 다른 메시지를 막지 않게 격리
                logger.exception("location batch save failed, will be redelivered")
                continue
            self.queue.delete(receipt)
            done += 1
        return done


@dataclass
class SubscriptionConsumer:
    """구독 대기열의 E-2(동의 철회 · 탈퇴)를 처리. 다른 종류는 삭제만 함."""

    queue: SubscriptionQueuePort
    handler: ConsentWithdrawnHandler
    config: ConfigPort

    def run_once(self) -> int:
        """한 번 꺼내 처리, 삭제한 메시지 수 반환."""
        snap = self.config.get_snapshot([ck.WORKER_BATCH_SIZE, ck.QUEUE_WAIT_SECONDS])
        messages = self.queue.receive(snap.int_value(ck.WORKER_BATCH_SIZE), snap.int_value(ck.QUEUE_WAIT_SECONDS))
        done = 0
        for receipt, body in messages:
            if self._handle(body):
                self.queue.delete(receipt)
                done += 1
        return done

    def _handle(self, body: dict[str, Any]) -> bool:
        """삭제해도 되는 메시지인지(처리 완료 · 대상 아님) 판단."""
        if UNPARSABLE_MARK in body:
            logger.error("subscription message unparsable, left for dead letter queue")
            return False
        if body.get("event_type") != COUPLE_CONSENT_WITHDRAWN:
            return True
        try:
            return self.handler.handle(body) == "ACKED"
        except Exception:  # noqa: BLE001 - 처리 실패는 삭제하지 않고 다시 받음
            logger.exception("consent withdrawn handling failed, will be redelivered")
            return False
