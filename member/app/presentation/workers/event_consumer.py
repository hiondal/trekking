"""구독 대기열 소비자: 나들이 마침 사건(E-5)을 받아 마침 문자 작업을 적재함."""
import logging
import threading

from app.application.services import MemberServices

logger = logging.getLogger(__name__)


def consume_once(services: MemberServices, max_messages: int, wait_seconds: int) -> int:
    """메시지를 한 묶음 받아 처리하고 처리 완료한 건수를 반환함.

    성공하거나 이미 처리한 사건이면 지움. 처리 오류는 지우지 않아 가시성 시간 뒤 재전달되고, 한도를 넘으면 대기열의 DLQ로 감.
    """
    done = 0
    for message in services.queue.receive(max_messages, wait_seconds):
        try:
            services.finish_notice.handle(_unwrap(message.body))
        except Exception:  # noqa: BLE001
            logger.exception("사건 처리 실패 receive_count=%s", message.receive_count)
            continue
        services.queue.ack(message.receipt)
        done += 1
    return done


def _unwrap(body: str) -> str:
    """SNS 전달 봉투(Message 필드)가 있으면 안쪽 본문을 꺼내고, 없으면 그대로 돌려줌."""
    import json

    try:
        outer = json.loads(body)
    except json.JSONDecodeError:
        return body
    inner = outer.get("Message") if isinstance(outer, dict) else None
    return inner if isinstance(inner, str) else body


def run_consumer_loop(services: MemberServices, max_messages: int, wait_seconds: int,
                      stop: threading.Event | None = None) -> None:
    """소비를 계속 반복함. 대기열 오류는 기록하고 잠시 뒤 다시 시도함."""
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            consume_once(services, max_messages, wait_seconds)
        except Exception:  # noqa: BLE001
            logger.exception("대기열 받기 실패")
            stop.wait(5)
