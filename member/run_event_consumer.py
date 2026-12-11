"""구독 대기열 소비자 실행 스크립트(나들이 마침 사건 E-5 수신)."""
from app.bootstrap import create_service
from app.infrastructure.settings import load_settings
from app.presentation.workers.event_consumer import run_consumer_loop

if __name__ == "__main__":
    settings = load_settings()
    run_consumer_loop(create_service(), settings.consumer_max_messages, settings.consumer_wait_seconds)
