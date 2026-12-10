"""일회용 번호 · 간편 핀 확인 규칙(잠김 · 만료 · 틀린 횟수)."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from app.domain.entities import Device, VerificationCode


class CodeCheck(StrEnum):
    """번호 확인 결과."""

    OK = "OK"
    LOCKED = "LOCKED"
    EXPIRED = "EXPIRED"
    USED = "USED"
    MISMATCH = "MISMATCH"
    LOCKED_NOW = "LOCKED_NOW"


@dataclass(frozen=True)
class AttemptPolicy:
    """틀린 횟수 한도와 잠김 시간."""

    max_failures: int
    lock_minutes: int


@dataclass(frozen=True)
class PinLockStep:
    """누적 틀린 횟수 단계별 잠김 시간."""

    total_failures: int
    lock_minutes: int


def parse_lock_steps(raw: str) -> list[PinLockStep]:
    """설정 문자열 '누적횟수:분,누적횟수:분'을 단계 목록으로 바꿈."""
    steps: list[PinLockStep] = []
    for part in raw.split(","):
        if part.strip():
            count, minutes = part.split(":")
            steps.append(PinLockStep(int(count), int(minutes)))
    return sorted(steps, key=lambda step: step.total_failures)


def check_code(code: VerificationCode, matched: bool, now: datetime, policy: AttemptPolicy) -> CodeCheck:
    """일회용 번호 한 번 확인 결과를 판정하고 번호 기록 상태를 바꿈.

    순서: 잠김 → 사용됨 → 만료 → 일치 여부. 틀리면 틀린 횟수를 올리고 한도에 닿으면 잠금 시각을 적음.
    """
    if code.locked_until is not None and code.locked_until > now:
        return CodeCheck.LOCKED
    if code.used_at is not None:
        return CodeCheck.USED
    if code.expires_at <= now:
        return CodeCheck.EXPIRED
    if matched:
        code.used_at = now
        code.failed_count = 0
        return CodeCheck.OK
    code.failed_count += 1
    if code.failed_count >= policy.max_failures:
        code.locked_until = now + timedelta(minutes=policy.lock_minutes)
        code.failed_count = 0
        return CodeCheck.LOCKED_NOW
    return CodeCheck.MISMATCH


def remaining_attempts(failed_count: int, max_failures: int) -> int:
    """잠기기 전까지 남은 횟수를 반환함."""
    return max(0, max_failures - failed_count)


def record_pin_failure(device: Device, now: datetime, policy: AttemptPolicy, steps: list[PinLockStep]) -> bool:
    """핀 틀림을 기록함. 연속 한도 또는 누적 단계에 닿으면 잠그고 True를 반환함."""
    device.consecutive_failures += 1
    device.total_failures += 1
    lock_minutes = 0
    for step in steps:
        if device.total_failures == step.total_failures:
            lock_minutes = max(lock_minutes, step.lock_minutes)
    if device.consecutive_failures >= policy.max_failures:
        lock_minutes = max(lock_minutes, policy.lock_minutes)
    if lock_minutes:
        device.locked_until = now + timedelta(minutes=lock_minutes)
        device.consecutive_failures = 0
        return True
    return False


def record_pin_success(device: Device, now: datetime) -> None:
    """핀 일치: 연속 틀린 횟수를 지우고 마지막 사용 시각을 적음(누적 횟수는 유지)."""
    device.consecutive_failures = 0
    device.locked_until = None
    device.last_seen_at = now


def is_locked(locked_until: datetime | None, now: datetime) -> bool:
    """잠김 중인지 확인함."""
    return locked_until is not None and locked_until > now
