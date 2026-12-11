"""아웃박스 중계 작업자: 주기적으로 문자 작업과 사건을 내보냄."""
import logging
import threading

from app.application.services import MemberServices

logger = logging.getLogger(__name__)


def run_relay_loop(services: MemberServices, interval_seconds: float, stop: threading.Event | None = None) -> None:
    """중계를 주기마다 반복함. 한 주기의 오류는 기록하고 다음 주기에 다시 시도함. stop이 설정되면 끝남."""
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            sms = services.sms.relay_once()
            events = services.event_relay.relay_once()
            if sms.processed or sms.failed or events.processed or events.failed:
                logger.info("중계 문자 %s건(실패 %s) 사건 %s건(실패 %s)", sms.processed, sms.failed,
                            events.processed, events.failed)
        except Exception:  # noqa: BLE001 - 작업자는 한 주기 실패로 멈추지 않음
            logger.exception("아웃박스 중계 주기 실패")
        stop.wait(interval_seconds)
