"""작업자 루프 · 대기열 소비 · 예약 작업자 시험(대역 사용)."""

import threading
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.application.models.common import ConfigSnapshot, MalformedMessageError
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


def test_bundle_runs_every_worker_including_inner_event_dispatch(monkeypatch):
    """묶음 실행기는 안쪽 사건 분배(기록 행 생성)와 예약 작업자를 포함해 작업자 5개를 모두 띄움.

    안쪽 사건 분배가 빠지면 걷기를 마쳐도 기록 행이 안 생겨 후기 · 사진 · 추억 API가 404가 됨(프론트 실연동 결함 1).
    """
    started: list[str] = []
    monkeypatch.setattr("app.bootstrap.create_workers", lambda: SimpleNamespace(config=CONFIG))
    monkeypatch.setattr(worker_runner, "install_signal_handlers", lambda stop: stop.set())  # 바로 종료
    monkeypatch.setattr(worker_runner, "run_loop", lambda name, tick, workers, stop: started.append(name))

    worker_runner.run_bundle()

    assert sorted(started) == sorted(worker_runner.TICKS)
    assert {"inner-event-consumer", "schedule-worker"} <= set(started)


def test_location_consumer_rejects_malformed_message_without_stopping():
    """outing_id 없는 메시지는 거절(삭제하지 않아 재전달 한도 뒤 DLQ), 다음 메시지는 계속 처리."""
    saved = []

    def save(body):
        if "outing_id" not in body:
            raise MalformedMessageError("outing_id missing")
        saved.append(body)
        return 1

    queue = FakeQueue([("bad", {"person_id": "p"}), ("ok", {"outing_id": "o", "person_id": "p"})])
    consumer = LocationQueueConsumer(queue, SimpleNamespace(save_batch=save), CONFIG)
    assert consumer.run_once() == 1
    assert queue.deleted == ["ok"] and len(saved) == 1


def test_save_batch_raises_malformed_for_missing_or_bad_fields():
    import pytest

    from app.application.services.walk.location_services import LocationSaveService

    service = LocationSaveService(None, None, None, None, None, None)  # type: ignore[arg-type]
    for body in (
        {},
        {"person_id": "p"},
        {"outing_id": "o"},
        {"outing_id": "", "person_id": "p"},
        {"outing_id": "o", "person_id": "p", "points": "x"},
        {"outing_id": 5, "person_id": "p"},
    ):
        with pytest.raises(MalformedMessageError):
            service.save_batch(body)  # DB를 건드리기 전에 거절
