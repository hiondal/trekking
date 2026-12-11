"""바깥 호출 보호 부품: 차단기(Circuit Breaker). 제한 시간은 호출 쪽이 정하고, 재시도는 서비스(정기 작업)가 맡음."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TypeVar

from app.application.models.common import DependencyUnavailableError

T = TypeVar("T")


class CircuitBreaker:
    """연속 실패가 기준에 닿으면 일정 시간 호출을 막고, 시간이 지나면 한 번 시험 호출(반열림)을 허용함."""

    def __init__(
        self, name: str, failure_threshold: int, open_seconds: int, monotonic: Callable[[], float] = time.monotonic
    ):
        self._name, self._threshold, self._open_seconds, self._monotonic = (
            name,
            failure_threshold,
            open_seconds,
            monotonic,
        )
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at: float | None = None

    def call(self, action: Callable[[], T]) -> T:
        """차단기를 거쳐 호출함.

        예외: 열려 있으면 호출 없이 DependencyUnavailableError.
        action의 DependencyUnavailableError는 실패로 세고 그대로 전달함.
        """
        with self._lock:
            if self._opened_at is not None:
                if self._monotonic() - self._opened_at < self._open_seconds:
                    raise DependencyUnavailableError(f"{self._name} 차단기 열림")
                self._opened_at = self._monotonic()  # 반열림: 다음 한 번만 통과시키고 그동안 다른 호출은 막음
        try:
            result = action()
        except DependencyUnavailableError:
            self._record_failure()
            raise
        with self._lock:
            self._failures, self._opened_at = 0, None
        return result

    def _record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self._threshold:
                self._opened_at = self._monotonic()

    @property
    def is_open(self) -> bool:
        """지금 차단기가 열려 있는지(시험 · 운영 확인용)."""
        with self._lock:
            return self._opened_at is not None and self._monotonic() - self._opened_at < self._open_seconds
