"""코스 서비스 정기 작업 실행기(날씨 갱신 · 통제 갱신 · 일일 쉼터 점검 · 보관 정리)."""
import threading

from app.bootstrap import create_service
from app.infrastructure.system_clock import SystemClock
from app.presentation.workers import ScheduledJobs, loop_forever

if __name__ == "__main__":
    services = create_service()
    jobs = ScheduledJobs(services, SystemClock())
    loop_forever(
        jobs.run_due,
        lambda: float(services.policy().value("worker_settings")["job_poll_seconds"]),
        threading.Event(),
    )
