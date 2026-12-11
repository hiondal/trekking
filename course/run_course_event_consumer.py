"""코스 서비스 구독 사건 소비 작업자(E-2 · E-6 · E-7 · E-8 · E-9)."""
import threading

from app.bootstrap import create_service
from app.presentation.workers import consume_once, loop_forever

if __name__ == "__main__":
    services = create_service()
    loop_forever(lambda: consume_once(services), lambda: 0, threading.Event())  # 긴 폴링이 대기를 대신함
