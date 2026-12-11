"""작업자 진입점: location-queue-consumer."""

from app.presentation.worker_runner import run_worker

if __name__ == "__main__":
    run_worker("location-queue-consumer")
