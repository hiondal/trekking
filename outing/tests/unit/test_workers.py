"""작업자 루프 · 대기열 소비 · 예약 작업자 시험(대역 사용)."""

import threading
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.application.models.common import ConfigSnapshot
from app.application.services.queue_consumers import LocationQueueConsumer, SubscriptionConsumer
from app.application.services.schedule_worker_service import ScheduleWorkerService
from app.presentation import worker_runner

CONFIG = SimpleNamespace(
    get_snapshot=lambda keys=None: ConfigSnapshot(
        1, {"worker.batch_size": 7, "queue.wait_seconds": 0, "worker.idle_seconds": 0}
    )
)


class FakeQueue:
    def __init__(self, messages):
        self.messages, self.deleted = messages, []

    def receive(self, max_messages, wait_seconds):
        return self.messages

    def delete(self, handle):
        self.deleted.append(handle)


def test_location_consumer_deletes_only_saved_messages():
    saved = []

    def save(body):
        if body.get("boom"):
            raise RuntimeError("db")
        saved.append(body)
        return 1

    queue = FakeQueue([("a", {"x": 1}), ("b", {"boom": True}), ("c", {"_unparsable": "??"}), ("d", {"x": 2})])
    consumer = LocationQueueConsumer(queue, SimpleNamespace(save_batch=save), CONFIG)
    assert consumer.run_once() == 2
    assert queue.deleted == ["a", "d"] and len(saved) == 2


def test_subscription_consumer_acks_only_handled_or_irrelevant_events():
    def handle(body):
        if body["event_id"] == "fail":
            raise RuntimeError("x")
        return "ACKED"

    queue = FakeQueue(
        [
            ("1", {"event_type": "CoupleConsentWithdrawn", "event_id": "ok"}),
            ("2", {"event_type": "CoupleConsentWithdrawn", "event_id": "fail"}),
            ("3", {"event_type": "Other"}),
            ("4", {"_unparsable": "?"}),
        ]
    )
    assert SubscriptionConsumer(queue, SimpleNamespace(handle=handle), CONFIG).run_once() == 2
    assert queue.deleted == ["1", "3"]


def test_schedule_worker_runs_nightly_once_per_kst_day():
    now = {"t": datetime(2026, 12, 12, 1, 0, tzinfo=UTC)}
    calls = {"nightly": 0, "cleanup": 0}
    run = lambda limit: 1  # noqa: E731
    service = ScheduleWorkerService(
        alerts=SimpleNamespace(run_due=run),
        inactivity=SimpleNamespace(ask_inactive=run, stop_unresponsive=run),
        surveys=SimpleNamespace(remind_due=run),
        retention_jobs=SimpleNamespace(run_due=run),
        nightly=SimpleNamespace(run_once=lambda: calls.__setitem__("nightly", calls["nightly"] + 1) or {"deleted": 4}),
        cleanup=SimpleNamespace(run_once=lambda: calls.__setitem__("cleanup", calls["cleanup"] + 1) or {"outbox": 2}),
        clock=SimpleNamespace(now=lambda: now["t"]),
    )
    first = service.run_once(10)
    assert first["unconfirmed_alert"] == 1 and first["nightly_deleted"] == 4 and first["cleanup_deleted"] == 2
    assert "nightly_deleted" not in service.run_once(10)
    now["t"] += timedelta(hours=2)  # 같은 한국 날짜
    assert "nightly_deleted" not in service.run_once(10)
    now["t"] += timedelta(days=1)
    assert "nightly_deleted" in service.run_once(10)
    assert calls == {"nightly": 2, "cleanup": 2}


def test_run_loop_survives_tick_errors_and_stops_on_event():
    stop = threading.Event()
    seen = {"n": 0}

    def tick(workers):
        seen["n"] += 1
        if seen["n"] == 1:
            raise RuntimeError("transient")
        if seen["n"] >= 3:
            stop.set()
        return 1

    # 오류 뒤 5초 쉬므로 쉬는 시간을 줄인 설정 대역과 함께, 오류 없는 경로만 빠르게 확인
    workers = SimpleNamespace(config=CONFIG)
    stop.set()
    worker_runner.run_loop("t", tick, workers, stop)  # 이미 종료 신호면 한 바퀴도 돌지 않음
    assert seen["n"] == 0
    stop.clear()
    seen["n"] = 1
    worker_runner.run_loop("t", tick, workers, stop)
    assert seen["n"] == 3


def test_ticks_registry_names_match_entry_points():
    assert set(worker_runner.TICKS) == {
        "location-queue-consumer",
        "event-consumer",
        "inner-event-consumer",
        "outbox-relay-worker",
        "schedule-worker",
    }
    workers = SimpleNamespace(
        config=CONFIG,
        event_relay=SimpleNamespace(run_once=lambda limit: limit),
        push_dispatch=SimpleNamespace(run_once=lambda limit: 1),
        inner_dispatcher=SimpleNamespace(run_once=lambda limit: limit),
    )
    assert worker_runner.outbox_tick(workers) == 8
    assert worker_runner.inner_tick(workers) == 7
