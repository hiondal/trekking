"""백킹서비스 준비 확인 어댑터(DB · 메시지 대기열)."""
import logging
from typing import Any

from sqlalchemy import text

from app.application.ports import HealthProbePort
from app.infrastructure.database import DbSessionContext

logger = logging.getLogger(__name__)


class BackingServiceHealthProbe(HealthProbePort):
    """HealthProbePort를 DB `SELECT 1`과 대기열 속성 조회로 구현함. 실패 상세는 응답에 싣지 않고 로그에만 남김."""

    def __init__(self, context: DbSessionContext, sqs_client: Any, queue_url: str):
        self._context = context
        self._sqs = sqs_client
        self._queue_url = queue_url

    def check(self) -> dict[str, str]:
        """항목별 'UP' 또는 'DOWN'을 반환함."""
        result = {}
        try:
            with self._context.session() as session:
                session.execute(text("SELECT 1"))
            result["database"] = "UP"
        except Exception:  # noqa: BLE001 - 준비 확인은 어떤 오류든 DOWN으로 알림
            logger.warning("DB 준비 확인 실패", exc_info=True)
            result["database"] = "DOWN"
        try:
            self._sqs.get_queue_attributes(QueueUrl=self._queue_url, AttributeNames=["QueueArn"])
            result["messaging"] = "UP"
        except Exception:  # noqa: BLE001
            logger.warning("대기열 준비 확인 실패", exc_info=True)
            result["messaging"] = "DOWN"
        return result
