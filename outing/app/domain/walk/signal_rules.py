"""'우리 쉼' 신호 묶기 · 지연 규칙."""

from datetime import datetime

from app.domain.walk.enums import SignalResult


def decide_signal(last_pressed_at: datetime | None, pressed_at: datetime, bundle_seconds: int) -> SignalResult:
    """직전 신호와 비교해 묶기(BUNDLED) 또는 새 발송(SENT)을 정함(경계 포함 묶음)."""
    if last_pressed_at is None:
        return SignalResult.SENT
    gap = (pressed_at - last_pressed_at).total_seconds()
    if 0 <= gap <= bundle_seconds:
        return SignalResult.BUNDLED
    return SignalResult.SENT


def delayed_minutes(pressed_at: datetime, now: datetime) -> int:
    """누른 시각보다 늦게 도착한 분 수(1분 미만이면 0)."""
    gap = (now - pressed_at).total_seconds()
    return max(0, int(gap // 60))
