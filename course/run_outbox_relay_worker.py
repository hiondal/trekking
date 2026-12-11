"""코스 서비스 아웃박스 전달 작업자(사건 주제 발행 · 묶음 발행)."""
import threading

from app.bootstrap import create_service
from app.presentation.workers import loop_forever, relay_once

if __name__ == "__main__":
    services = create_service()
    loop_forever(
        lambda: relay_once(services),
        lambda: float(services.policy().value("worker_settings")["outbox_poll_seconds"]),
        threading.Event(),
    )
