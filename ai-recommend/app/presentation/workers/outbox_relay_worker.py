"""OutboxRelayWorker: 아웃박스 PENDING 사건을 주기적으로 사건 주제에 발행함."""
import logging
import signal
import time
from collections.abc import Callable

from app.application.models import AiRecommendError
from app.application.services.event_relay_service import EventRelayService

logger = logging.getLogger(__name__)


class OutboxRelayWorker:
    """보낼 사건이 있으면 바로 다음 묶음, 없으면 interval_seconds 쉬고 다시 확인함."""

    def __init__(self, relay: EventRelayService, batch_size: int, interval_seconds: float,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.relay = relay
        self.batch_size = batch_size
        self.interval_seconds = interval_seconds
        self._sleep = sleep
        self._stopping = False

    def run_once(self) -> int:
        """한 묶음 중계. DB 장애는 다음 주기에 다시 시도(0 반환)."""
        try:
            return self.relay.relay_pending(self.batch_size)
        except AiRecommendError as error:
            logger.warning("아웃박스 중계 실패 code=%s", error.code)
            return 0

    def run_forever(self) -> None:
        """종료 신호(SIGINT · SIGTERM)까지 반복함."""
        def stop(_signum: int, _frame: object) -> None:
            self._stopping = True

        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
        while not self._stopping:
            if self.run_once() == 0:
                self._sleep(self.interval_seconds)
