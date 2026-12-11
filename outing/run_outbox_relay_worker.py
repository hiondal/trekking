"""작업자 진입점: outbox-relay-worker."""

from app.presentation.worker_runner import run_worker

if __name__ == "__main__":
    run_worker("outbox-relay-worker")
