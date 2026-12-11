"""간편 핀 · 일회용 번호 규칙: 틀린 횟수 경계(4 · 5 · 6회)와 누적 잠김."""
from datetime import UTC, datetime

from app.domain.credential_rules import (
    AttemptPolicy,
    PinLockStep,
    parse_lock_steps,
    record_pin_failure,
    record_pin_success,
)
from app.domain.entities import Device
from app.domain.enums import DeviceStatus, Platform

NOW = datetime(2026, 12, 11, tzinfo=UTC)
POLICY = AttemptPolicy(max_failures=5, lock_minutes=10)
STEPS = [PinLockStep(10, 60), PinLockStep(15, 1440)]


def _device() -> Device:
    return Device("d1", "p1", Platform.ANDROID, "tok", DeviceStatus.CONNECTED, NOW)


def test_four_failures_do_not_lock():
    """연속 4회 틀림은 잠기지 않음."""
    device = _device()
    results = [record_pin_failure(device, NOW, POLICY, STEPS) for _ in range(4)]
    assert results == [False] * 4
    assert device.locked_until is None
    assert device.consecutive_failures == 4


def test_fifth_failure_locks_ten_minutes_and_resets_streak():
    """연속 5회째에 10분 잠기고 연속 횟수는 0으로 돌아감."""
    device = _device()
    for _ in range(4):
        record_pin_failure(device, NOW, POLICY, STEPS)
    assert record_pin_failure(device, NOW, POLICY, STEPS) is True
    assert (device.locked_until - NOW).total_seconds() == 600
    assert device.consecutive_failures == 0


def test_sixth_attempt_after_lock_counts_from_new_streak():
    """잠긴 뒤 6번째 틀림은 새 연속 1회로 세어지고 다시 잠기지 않음."""
    device = _device()
    for _ in range(5):
        record_pin_failure(device, NOW, POLICY, STEPS)
    assert record_pin_failure(device, NOW, POLICY, STEPS) is False
    assert device.consecutive_failures == 1
    assert device.total_failures == 6


def test_total_failures_ten_locks_sixty_minutes():
    """누적 10회째는 설정 단계(60분)로 잠김. 성공은 누적 횟수를 지우지 않음."""
    device = _device()
    for _ in range(9):
        record_pin_failure(device, NOW, POLICY, STEPS)
        if device.locked_until:
            record_pin_success(device, NOW)
    assert device.total_failures == 9
    assert record_pin_failure(device, NOW, POLICY, STEPS) is True
    assert (device.locked_until - NOW).total_seconds() == 3600


def test_parse_lock_steps_sorts_by_count():
    """설정 문자열을 누적 횟수 순 단계로 바꿈."""
    assert parse_lock_steps("15:1440,10:60") == [PinLockStep(10, 60), PinLockStep(15, 1440)]
