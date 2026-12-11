"""작업자 진입점 공통: 한 바퀴(tick) 반복 · 종료 신호 · 일시 오류 후 쉬었다 재시도."""

import logging
import signal
import threading
from collections.abc import Callable

from app.application.container import WorkerContainer
from app.application.services import config_keys as ck

logger = logging.getLogger(__name__)

Tick = Callable[[WorkerContainer], int]


def _batch(workers: WorkerContainer) -> int:
    """한 바퀴 처리 수(설정 표)."""
    return workers.config.get_snapshot([ck.WORKER_BATCH_SIZE]).int_value(ck.WORKER_BATCH_SIZE)


def location_tick(workers: WorkerContainer) -> int:
    """위치 대기열 소비."""
    return workers.location_consumer.run_once()


def event_tick(workers: WorkerContainer) -> int:
    """구독 대기열(E-2) 소비."""
    return workers.subscription_consumer.run_once()


def inner_tick(workers: WorkerContainer) -> int:
    """안쪽 사건 분배."""
    return workers.inner_dispatcher.run_once(_batch(workers))


def outbox_tick(workers: WorkerContainer) -> int:
    """아웃박스 중계: 서비스 간 사건 발행 + 푸시 전달 작업."""
    limit = _batch(workers)
    return workers.event_relay.run_once(limit) + workers.push_dispatch.run_once(limit)


def schedule_tick(workers: WorkerContainer) -> int:
    """만기 예약 처리 + 하루 한 번 밤 정리."""
    return sum(workers.schedule.run_once(_batch(workers)).values())


TICKS: dict[str, Tick] = {
    "location-queue-consumer": location_tick,
    "event-consumer": event_tick,
    "inner-event-consumer": inner_tick,
    "outbox-relay-worker": outbox_tick,
    "schedule-worker": schedule_tick,
}


def run_loop(name: str, tick: Tick, workers: WorkerContainer, stop: threading.Event) -> None:
    """종료 신호 전까지 반복. 처리할 게 없으면 설정 표의 쉬는 시간만큼 기다림. 오류는 기록하고 이어감."""
    logger.info("worker started name=%s", name)
    while not stop.is_set():
        try:
            handled = tick(workers)
            idle = workers.config.get_snapshot([ck.WORKER_IDLE_SECONDS]).int_value(ck.WORKER_IDLE_SECONDS)
        except Exception:  # noqa: BLE001 - 일시 오류로 작업자가 죽지 않게 함
            logger.exception("worker tick failed name=%s", name)
            handled, idle = 0, 5
        if handled == 0:
            stop.wait(idle)
    logger.info("worker stopped name=%s", name)


def install_signal_handlers(stop: threading.Event) -> None:
    """SIGTERM · SIGINT에서 정상 종료."""
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())


def run_worker(name: str) -> None:
    """이름으로 작업자 하나를 실행(메인 스레드)."""
    from app.bootstrap import create_workers  # 지연 import: 조립은 이 시점에 한 번만

    logging.basicConfig(level=logging.INFO)
    stop = threading.Event()
    install_signal_handlers(stop)
    run_loop(name, TICKS[name], create_workers(), stop)


def run_bundle() -> None:
    """작업자 5개를 스레드로 함께 실행(로컬 개발용)."""
    from app.bootstrap import create_workers

    logging.basicConfig(level=logging.INFO)
    stop = threading.Event()
    install_signal_handlers(stop)
    workers = create_workers()
    threads = [
        threading.Thread(target=run_loop, args=(name, tick, workers, stop), name=name, daemon=True)
        for name, tick in TICKS.items()
    ]
    for thread in threads:
        thread.start()
    stop.wait()
    for thread in threads:
        thread.join(timeout=10)
