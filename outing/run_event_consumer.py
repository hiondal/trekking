"""작업자 진입점: event-consumer."""

from app.presentation.worker_runner import run_worker

if __name__ == "__main__":
    run_worker("event-consumer")
