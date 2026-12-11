"""미동의 정리 · 보관 기간 정리 실행 스크립트(하루 1회 지정 시각, --once면 즉시 한 번)."""
import sys

from app.bootstrap import create_service
from app.infrastructure.settings import load_settings
from app.presentation.workers.pending_cleanup_job import run_cleanup_daily, run_cleanup_once

if __name__ == "__main__":
    service = create_service()
    if "--once" in sys.argv:
        run_cleanup_once(service)
    else:
        run_cleanup_daily(service, load_settings().cleanup_run_hour_local)
