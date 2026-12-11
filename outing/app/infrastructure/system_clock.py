"""시스템 시계(주입 가능한 현재 시각)."""

from datetime import UTC, datetime

from app.application.ports import ClockPort


class SystemClock(ClockPort):
    """운영 시계. 시험은 같은 모양의 고정 시계를 주입함."""

    def now(self) -> datetime:
        """UTC 현재 시각(시간대 포함)."""
        return datetime.now(UTC)
