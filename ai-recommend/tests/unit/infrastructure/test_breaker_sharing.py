"""차단기 상태 공유: 바뀔 때만 공유 행에 씀, 공유 실패는 무시, API 지표는 공유 행을 읽음."""
from datetime import UTC, datetime, timedelta

from app.application.models import SharedBreakerState
from app.application.services.ops_status_service import OpsStatusService
from app.infrastructure.circuit_breaker import CircuitBreaker
from tests.fakes import NOW, FakeConfig, FakeLlm, FakeQueue, FakeRecommendRepo, FakeSentenceRepo, FakeUsage, FixedClock


class MemoryBreakerStore:
    def __init__(self, fail: bool = False) -> None:
        self.saved: list[SharedBreakerState] = []
        self.fail = fail

    def save(self, state: SharedBreakerState) -> None:
        if self.fail:
            raise RuntimeError("db down")
        self.saved.append(state)

    def load(self, breaker_key: str) -> SharedBreakerState | None:
        rows = [row for row in self.saved if row.breaker_key == breaker_key]
        return rows[-1] if rows else None


def test_breaker_publishes_only_on_change():
    clock = {"t": 0.0}
    store = MemoryBreakerStore()
    breaker = CircuitBreaker(2, 300, monotonic=lambda: clock["t"], state_store=store, reporter="ai-worker:h:1")
    breaker.record_success()  # 이미 CLOSED · 0 → 쓰지 않음
    assert store.saved == []
    breaker.record_failure()
    breaker.record_failure()
    assert [row.state for row in store.saved] == ["CLOSED", "OPEN"]
    opened = store.saved[-1]
    assert opened.failure_count == 2 and opened.open_until == opened.opened_at + timedelta(seconds=300)
    assert opened.reporter == "ai-worker:h:1" and opened.breaker_key == "groq"
    clock["t"] = 301
    assert breaker.allow() and store.saved[-1].state == "HALF_OPEN"
    breaker.record_success()
    assert store.saved[-1].state == "CLOSED" and store.saved[-1].failure_count == 0


def test_store_failure_does_not_break_breaker():
    breaker = CircuitBreaker(1, 300, state_store=MemoryBreakerStore(fail=True))
    breaker.record_failure()
    assert breaker.snapshot().state == "OPEN" and breaker.allow() is False


def test_shared_state_shows_half_open_after_open_until():
    opened = datetime(2026, 12, 11, 2, 0, tzinfo=UTC)
    row = SharedBreakerState("groq", "OPEN", 5, opened, opened + timedelta(seconds=300), "w")
    assert row.to_metrics(opened + timedelta(seconds=10)).state == "OPEN"
    assert row.to_metrics(opened + timedelta(seconds=300)).state == "HALF_OPEN"


def _ops(store):
    return OpsStatusService(FakeRecommendRepo(), FakeSentenceRepo(), FakeQueue(), FakeUsage(), FakeLlm(),
                            FakeConfig(), FixedClock(), breaker_state=store)


def test_metrics_reads_worker_shared_state_instead_of_api_process():
    store = MemoryBreakerStore()
    store.save(SharedBreakerState("groq", "OPEN", 5, NOW, NOW + timedelta(seconds=300), "ai-worker:h:1"))
    metrics = _ops(store).collect_metrics()
    assert metrics.circuit_breaker.state == "OPEN" and metrics.circuit_breaker.recent_failure_count == 5


def test_metrics_falls_back_to_process_state_when_never_shared():
    assert _ops(MemoryBreakerStore()).collect_metrics().circuit_breaker.state == "CLOSED"
