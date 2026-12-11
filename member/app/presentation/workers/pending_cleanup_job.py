"""미동의 정리 · 보관 기간 정리 작업: 하루 1회 서비스 지역 지정 시각에 실행함."""
import logging
import threading
from datetime import timedelta

from app.application.services import MemberServices

logger = logging.getLogger(__name__)


def run_cleanup_once(services: MemberServices) -> None:
    """미동의 정리(삭제 → 6일째 안내)와 보관 기간 정리를 한 번 실행함. 두 작업은 서로 실패를 막지 않음."""
    for name, job in (("미동의 정리", services.pending_cleanup.run_once), ("보관 기간 정리", services.retention.run_once)):
        try:
            logger.info("%s 결과: %s", name, job())
        except Exception:  # noqa: BLE001
            logger.exception("%s 실패", name)


def run_cleanup_daily(services: MemberServices, run_hour_local: int, stop: threading.Event | None = None) -> None:
    """서비스 지역 시각이 run_hour_local이 되는 때마다 정리를 실행함."""
    stop = stop or threading.Event()
    while not stop.is_set():
        now = services.pending_cleanup.ctx.clock.now()
        offset = services.pending_cleanup.ctx.policy().utc_offset_hours
        local = now + timedelta(hours=offset)
        target = local.replace(hour=run_hour_local, minute=0, second=0, microsecond=0)
        if target <= local:
            target += timedelta(days=1)
        stop.wait((target - local).total_seconds())
        if not stop.is_set():
            run_cleanup_once(services)
