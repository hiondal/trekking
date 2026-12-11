"""LLM 호출 차단기(연속 실패 N회 → 열림 → 일정 시간 뒤 시험 호출 1회) + 상태 공유(선택)."""
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.application.models import CircuitBreakerMetrics, SharedBreakerState
from app.application.ports import BreakerStatePort

logger = logging.getLogger(__name__)


class CircuitBreaker:
    """차단 판단은 프로세스 안 상태로 함(DB 설계 8절: 차단기 상태는 프로세스 안, Redis 공유는 2단계).

    CLOSED: 통과. 연속 실패가 failure_threshold에 닿으면 OPEN.
    OPEN: open_seconds 동안 막음. 지나면 HALF_OPEN으로 바꾸고 시험 호출 1건만 통과.
    HALF_OPEN: 시험 호출 성공 → CLOSED, 실패 → 다시 OPEN.
    state_store를 주면 상태 · 실패 수가 바뀔 때마다 공유 행에 남김(API /internal/metrics가 작업자 상태를 봄).
    공유 행 쓰기 실패는 경고 로그만 남기고 차단 판단 · LLM 호출에는 영향을 주지 않음.
    """

    def __init__(self, failure_threshold: int, open_seconds: int,
                 monotonic: Callable[[], float] = time.monotonic, state_store: BreakerStatePort | None = None,
                 breaker_key: str = "groq", reporter: str = "") -> None:
        self.failure_threshold = failure_threshold
        self.open_seconds = open_seconds
        self.state = "CLOSED"
        self.failure_count = 0
        self.opened_at: datetime | None = None
        self._opened_monotonic = 0.0
        self._trial_in_flight = False
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._state_store = state_store
        self._breaker_key = breaker_key
        self._reporter = reporter

    def allow(self) -> bool:
        """이번 호출을 보내도 되는지. HALF_OPEN에서는 시험 호출 1건만 True."""
        with self._lock:
            before = self._mark()
            if self.state == "OPEN" and self._monotonic() - self._opened_monotonic >= self.open_seconds:
                self.state = "HALF_OPEN"
                self._trial_in_flight = False
            if self.state == "CLOSED":
                allowed = True
            elif self.state == "HALF_OPEN" and not self._trial_in_flight:
                self._trial_in_flight = True
                allowed = True
            else:
                allowed = False
            shared = self._changed(before)
        self._publish(shared)
        return allowed

    def record_success(self) -> None:
        """성공: 닫고 실패 수를 0으로."""
        with self._lock:
            before = self._mark()
            self.state = "CLOSED"
            self.failure_count = 0
            self.opened_at = None
            self._trial_in_flight = False
            shared = self._changed(before)
        self._publish(shared)

    def record_failure(self) -> None:
        """실패: 연속 실패 수를 올리고, 한도에 닿았거나 시험 호출이 실패하면 엶."""
        with self._lock:
            before = self._mark()
            self.failure_count += 1
            if self.state == "HALF_OPEN" or self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = datetime.now(UTC)
                self._opened_monotonic = self._monotonic()
                self._trial_in_flight = False
            shared = self._changed(before)
        self._publish(shared)

    def snapshot(self) -> CircuitBreakerMetrics:
        """현재 상태(외부 호출 없음)."""
        with self._lock:
            state = self.state
            if state == "OPEN" and self._monotonic() - self._opened_monotonic >= self.open_seconds:
                state = "HALF_OPEN"
            return CircuitBreakerMetrics(state=state,  # type: ignore[arg-type]
                                         recent_failure_count=self.failure_count, opened_at=self.opened_at)

    # ───────── 상태 공유 ─────────
    def _mark(self) -> tuple[str, int]:
        return self.state, self.failure_count

    def _changed(self, before: tuple[str, int]) -> SharedBreakerState | None:
        """잠금 안에서 부름. 상태 · 실패 수가 바뀌었으면 공유할 값을 만듦."""
        if self._state_store is None or before == self._mark():
            return None
        open_until = self.opened_at + timedelta(seconds=self.open_seconds) if self.opened_at else None
        return SharedBreakerState(breaker_key=self._breaker_key, state=self.state,  # type: ignore[arg-type]
                                  failure_count=self.failure_count, opened_at=self.opened_at, open_until=open_until,
                                  reporter=self._reporter)

    def _publish(self, shared: SharedBreakerState | None) -> None:
        """잠금 밖에서 공유 행에 씀(DB 대기가 차단 판단을 막지 않게)."""
        if shared is None or self._state_store is None:
            return
        try:
            self._state_store.save(shared)
        except Exception as error:  # noqa: BLE001 - 공유 실패가 문장 작업을 멈추면 안 됨
            logger.warning("차단기 상태 공유 실패 key=%s error=%s", self._breaker_key, type(error).__name__)
