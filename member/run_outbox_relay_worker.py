"""아웃박스 중계 작업자 실행 스크립트(문자 작업 발송 + 서비스 간 사건 발행)."""
from app.bootstrap import create_service
from app.infrastructure.settings import load_settings
from app.presentation.workers.outbox_relay_worker import run_relay_loop

if __name__ == "__main__":
    run_relay_loop(create_service(), load_settings().relay_interval_seconds)
