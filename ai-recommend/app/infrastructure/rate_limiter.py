"""LLM 요청 제한(동시 호출 수 · 분당 요청 수 · 분당 토큰 수)."""
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager


class RateLimiter:
    """업체 계정 한도 안에서 호출하도록 프로세스 안에서 막음.

    동시 호출은 세마포어, 분당 요청 · 토큰은 최근 60초 창(슬라이딩 윈도)으로 셈.
    창이 차 있으면 가장 오래된 기록이 창 밖으로 나갈 때까지 기다림.
    """

    _WINDOW_SECONDS = 60.0

    def __init__(self, max_concurrency: int, requests_per_minute: int, tokens_per_minute: int,
                 monotonic: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.max_concurrency = max_concurrency
        self.requests_per_minute = requests_per_minute
        self.tokens_per_minute = tokens_per_minute
        self._semaphore = threading.BoundedSemaphore(max_concurrency)
        self._events: deque[tuple[float, int]] = deque()
        self._lock = threading.Lock()
        self._monotonic = monotonic
        self._sleep = sleep

    def acquire(self, estimated_tokens: int) -> AbstractContextManager[None]:
        """호출 1건 자리를 잡음(with 블록이 끝나면 동시 호출 자리를 돌려줌)."""
        return self._acquire(estimated_tokens)

    @contextmanager
    def _acquire(self, estimated_tokens: int) -> Iterator[None]:
        self._semaphore.acquire()
        try:
            self._wait_for_window(estimated_tokens)
            yield
        finally:
            self._semaphore.release()

    def _wait_for_window(self, estimated_tokens: int) -> None:
        while True:
            with self._lock:
                now = self._monotonic()
                while self._events and now - self._events[0][0] >= self._WINDOW_SECONDS:
                    self._events.popleft()
                used_tokens = sum(tokens for _, tokens in self._events)
                fits_requests = len(self._events) < self.requests_per_minute
                fits_tokens = used_tokens + estimated_tokens <= self.tokens_per_minute or not self._events
                if fits_requests and fits_tokens:
                    self._events.append((now, estimated_tokens))
                    return
                wait = self._WINDOW_SECONDS - (now - self._events[0][0])
            self._sleep(max(wait, 0.01))
