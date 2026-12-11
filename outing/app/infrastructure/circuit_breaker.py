"""간단한 차단기(연속 실패 N회면 일정 시간 열림). 바깥 서비스 호출 어댑터가 함께 씀."""

import threading
import time
from collections.abc import Callable


class CircuitBreaker:
    """닫힘 → (연속 실패 한도) → 열림 → (대기 시간 경과) → 반열림 한 번 시도 → 닫힘 또는 다시 열림."""

    def __init__(
        self, failure_threshold: int, reset_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at: float | None = None

    def allow(self) -> bool:
        """호출해도 되는지. 열림 상태에서 대기 시간이 지났으면 한 번만 시도를 허용함."""
        with self._lock:
            if self._opened_at is None:
                return True
            if self._clock() - self._opened_at >= self._reset_seconds:
                self._opened_at = self._clock()  # 반열림: 다음 시도 전까지 다시 막음
                return True
            return False

    def record_success(self) -> None:
        """성공 기록(실패 횟수 초기화, 닫힘)."""
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def record_failure(self) -> None:
        """실패 기록(한도에 닿으면 열림)."""
        with self._lock:
            self._failures += 1
            if self._failures >= self._threshold:
                self._opened_at = self._clock()

    @property
    def is_open(self) -> bool:
        """열림 여부(시험 · 운영 확인용)."""
        with self._lock:
            return self._opened_at is not None
