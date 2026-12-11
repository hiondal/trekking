"""로컬 작업자 묶음 실행기: 사건 소비 · 아웃박스 전달 · 정기 작업 루프를 스레드로 함께 돌림(H-10)."""
import threading

from app.bootstrap import create_service
from app.infrastructure.system_clock import SystemClock
from app.presentation.workers import ScheduledJobs, consume_once, loop_forever, relay_once

if __name__ == "__main__":
    services = create_service()
    stop = threading.Event()
    jobs = ScheduledJobs(services, SystemClock())
    worker = services.policy().value("worker_settings")
    loops = [
        (lambda: consume_once(services), lambda: 0.0),
        (lambda: relay_once(services), lambda: float(worker["outbox_poll_seconds"])),
        (jobs.run_due, lambda: float(worker["job_poll_seconds"])),
    ]
    threads = [threading.Thread(target=loop_forever, args=(step, interval, stop), daemon=True) for step, interval in loops]
    for thread in threads:
        thread.start()
    stop.wait()
