"""ClockPort 구현(시스템 시각 · 실제 대기)."""
import time
from datetime import UTC, datetime

from app.application.ports import ClockPort


class SystemClock(ClockPort):
    """UTC 현재 시각과 time.sleep."""

    def now(self) -> datetime:
        """시간대(UTC) 포함 현재 시각."""
        return datetime.now(UTC)

    def sleep(self, seconds: float) -> None:
        """재시도 대기."""
        time.sleep(max(0.0, seconds))
