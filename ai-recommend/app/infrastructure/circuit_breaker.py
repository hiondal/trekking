"""LLM 호출 차단기(연속 실패 N회 → 열림 → 일정 시간 뒤 시험 호출 1회)."""
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime

from app.application.models import CircuitBreakerMetrics


class CircuitBreaker:
    """프로세스 안 상태(작업자 프로세스마다 따로 셈, 공유 저장소 없음).

    CLOSED: 통과. 연속 실패가 failure_threshold에 닿으면 OPEN.
    OPEN: open_seconds 동안 막음. 지나면 HALF_OPEN으로 바꾸고 시험 호출 1건만 통과.
    HALF_OPEN: 시험 호출 성공 → CLOSED, 실패 → 다시 OPEN.
    """

    def __init__(self, failure_threshold: int, open_seconds: int,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.failure_threshold = failure_threshold
        self.open_seconds = open_seconds
        self.state = "CLOSED"
        self.failure_count = 0
        self.opened_at: datetime | None = None
        self._opened_monotonic = 0.0
        self._trial_in_flight = False
        self._monotonic = monotonic
        self._lock = threading.Lock()

    def allow(self) -> bool:
        """이번 호출을 보내도 되는지. HALF_OPEN에서는 시험 호출 1건만 True."""
        with self._lock:
            if self.state == "OPEN" and self._monotonic() - self._opened_monotonic >= self.open_seconds:
                self.state = "HALF_OPEN"
                self._trial_in_flight = False
            if self.state == "CLOSED":
                return True
            if self.state == "HALF_OPEN" and not self._trial_in_flight:
                self._trial_in_flight = True
                return True
            return False

    def record_success(self) -> None:
        """성공: 닫고 실패 수를 0으로."""
        with self._lock:
            self.state = "CLOSED"
            self.failure_count = 0
            self.opened_at = None
            self._trial_in_flight = False

    def record_failure(self) -> None:
        """실패: 연속 실패 수를 올리고, 한도에 닿았거나 시험 호출이 실패하면 엶."""
        with self._lock:
            self.failure_count += 1
            if self.state == "HALF_OPEN" or self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = datetime.now(UTC)
                self._opened_monotonic = self._monotonic()
                self._trial_in_flight = False

    def snapshot(self) -> CircuitBreakerMetrics:
        """현재 상태(외부 호출 없음)."""
        with self._lock:
            state = self.state
            if state == "OPEN" and self._monotonic() - self._opened_monotonic >= self.open_seconds:
                state = "HALF_OPEN"
            return CircuitBreakerMetrics(state=state,  # type: ignore[arg-type]
                                         recent_failure_count=self.failure_count, opened_at=self.opened_at)
