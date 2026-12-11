"""시스템 시계 어댑터. 시험에서는 ClockPort 모양의 가짜 시계를 대신 주입함."""

from datetime import UTC, datetime

from app.application.ports import ClockPort


class SystemClock(ClockPort):
    """ClockPort를 운영체제 시각으로 구현함."""

    def now(self) -> datetime:
        """현재 UTC 시각(시간대 정보 포함)을 돌려줌."""
        return datetime.now(UTC)
