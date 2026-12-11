"""작업자 5개를 스레드로 함께 실행(로컬 개발용)."""

from app.presentation.worker_runner import run_bundle

if __name__ == "__main__":
    run_bundle()
