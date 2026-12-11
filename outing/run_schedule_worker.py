"""작업자 진입점: schedule-worker."""

from app.presentation.worker_runner import run_worker

if __name__ == "__main__":
    run_worker("schedule-worker")
