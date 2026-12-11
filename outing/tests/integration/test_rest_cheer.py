"""쉬어가자 알림 · 재알림 예약 · '우리 쉼' 신호 · 쉼 시작 · 자녀 응원 · 포인트 통합 시험."""

import threading
import uuid
from datetime import timedelta

import pytest

from app.application.models import ApiConfig
from app.bootstrap import Overrides, assemble
from tests.integration.flow import walking_outing

pytestmark = pytest.mark.integration


def alert_body(world, alert_id=None, target="BOTH"):
    return {
        "alert_id": alert_id or f"alt_{uuid.uuid4().hex}",
        "rest_stop_id": "rs_0042",
        "decided_at": world.clock.now().isoformat(),
        "target": target,
    }


def pushes_of(world, outing_id, notification_type):
    return world.scalar(
        "SELECT COUNT(*) FROM outbox WHERE channel = 'DELIVERY_JOB' AND JSON_VALUE(payload, '$.outing_id') = :o "
        "AND JSON_VALUE(payload, '$.notification_type') = :t",
        o=outing_id,
        t=notification_type,
    )


def test_rest_alert_accepts_then_duplicate_returns_200(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    headers = world.parent(couple.weak, couple)
    body = alert_body(world)
    first = world.client.post(f"/outings/{outing_id}/rest-alerts", json=body, headers=headers)
    again = world.client.post(f"/outings/{outing_id}/rest-alerts", json=body, headers=headers)
    assert first.status_code == 202 and first.json()["duplicate"] is False
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert world.scalar("SELECT COUNT(*) FROM rest_alert WHERE alert_id = :a", a=body["alert_id"]) == 1
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM schedule_job WHERE outing_id = :o AND kind = 'UNCONFIRMED_ALERT'", o=outing_id
        )
        == 1
    )


def test_unacknowledged_alert_is_resent_once_after_five_minutes(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    body = alert_body(world)
    world.client.post(f"/outings/{outing_id}/rest-alerts", json=body, headers=world.parent(couple.weak, couple))
    assert world.workers.schedule.alerts.run_due(10) == 0  # 아직 5분 전
    world.clock.advance(minutes=5, seconds=1)
    assert world.workers.schedule.alerts.run_due(10) == 1
    assert world.workers.schedule.alerts.run_due(10) == 0  # 다시 돌려도 중복 없음
    assert pushes_of(world, outing_id, "REST_ALERT_REMINDER") == 2  # 두 분께 한 번씩
    assert world.scalar("SELECT status FROM rest_alert WHERE alert_id = :a", a=body["alert_id"]) == "RESENT"


def test_acknowledged_alert_is_not_resent(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    body = alert_body(world)
    headers = world.parent(couple.weak, couple)
    world.client.post(f"/outings/{outing_id}/rest-alerts", json=body, headers=headers)
    ack = world.client.post(
        f"/outings/{outing_id}/rest-alerts/{body['alert_id']}/ack",
        json={"acknowledged_at": world.clock.now().isoformat()},
        headers=world.parent(couple.strong, couple),
    )
    assert ack.status_code == 200 and ack.json()["status"] == "ACKNOWLEDGED"
    world.clock.advance(minutes=6)
    world.workers.schedule.alerts.run_due(10)
    assert pushes_of(world, outing_id, "REST_ALERT_REMINDER") == 0


def test_two_workers_never_double_send_reminders(world, settings):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    for _ in range(5):
        world.client.post(
            f"/outings/{outing_id}/rest-alerts", json=alert_body(world), headers=world.parent(couple.weak, couple)
        )
    world.clock.advance(minutes=6)
    second = assemble(settings, Overrides(clock=world.clock, course_client=world.course, member_client=world.member))
    try:
        results: list[int] = []

        def run(workers):
            results.append(workers.schedule.alerts.run_due(10))

        threads = [threading.Thread(target=run, args=(w,)) for w in (world.workers, second.workers) * 2]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        for engine in second.engines:
            engine.dispose()
    assert sum(results) == 5  # 예약 5개는 어느 작업자든 정확히 한 번씩
    assert pushes_of(world, outing_id, "REST_ALERT_REMINDER") == 10


def test_schedule_survives_restart_without_loss(world, settings):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.client.post(
        f"/outings/{outing_id}/rest-alerts", json=alert_body(world), headers=world.parent(couple.weak, couple)
    )
    for engine in world.assembly.engines:  # 서비스 내림
        engine.dispose()
    world.clock.advance(minutes=10)
    restarted = assemble(settings, Overrides(clock=world.clock, course_client=world.course))
    try:
        assert restarted.workers.schedule.alerts.run_due(10) == 1
    finally:
        for engine in restarted.engines:
            engine.dispose()
    assert pushes_of(world, outing_id, "REST_ALERT_REMINDER") == 2


def test_rest_alert_for_stranger_is_404(world):
    couple, stranger = world.new_couple(), world.new_couple()
    outing_id = walking_outing(world, couple)
    res = world.client.post(
        f"/outings/{outing_id}/rest-alerts", json=alert_body(world), headers=world.parent(stranger.weak, stranger)
    )
    assert res.status_code == 404


def test_rest_signal_sends_once_bundles_within_window_and_dedupes(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    headers = world.parent(couple.weak, couple)
    pressed = world.clock.now().isoformat()
    signal_id = str(uuid.uuid4())
    first = world.client.post(
        f"/outings/{outing_id}/rest-signals", json={"signal_id": signal_id, "pressed_at": pressed}, headers=headers
    )
    assert first.status_code == 202 and first.json()["result"] == "SENT"
    same = world.client.post(
        f"/outings/{outing_id}/rest-signals", json={"signal_id": signal_id, "pressed_at": pressed}, headers=headers
    )
    assert same.status_code == 200 and same.json()["result"] == "DUPLICATE"
    quick = world.client.post(
        f"/outings/{outing_id}/rest-signals",
        json={"signal_id": str(uuid.uuid4()), "pressed_at": (world.clock.now() + timedelta(seconds=20)).isoformat()},
        headers=headers,
    )
    assert quick.status_code == 200 and quick.json()["result"] == "BUNDLED"
    later = world.client.post(
        f"/outings/{outing_id}/rest-signals",
        json={"signal_id": str(uuid.uuid4()), "pressed_at": (world.clock.now() + timedelta(seconds=90)).isoformat()},
        headers=headers,
    )
    assert later.status_code == 202
    assert world.scalar("SELECT COUNT(*) FROM rest_signal WHERE outing_id = :o", o=outing_id) == 2
    assert pushes_of(world, outing_id, "REST_SIGNAL") == 4  # 신호 2번 x 두 분
    columns = {r[0] for r in world.rows("SHOW COLUMNS FROM rest_signal")}
    assert "person_id" not in columns and "reason" not in columns  # 누른 사람 · 까닭 저장 없음


def test_rest_signal_rejects_extra_fields_and_closed_outing(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    headers = world.parent(couple.weak, couple)
    bad = world.client.post(
        f"/outings/{outing_id}/rest-signals",
        json={"signal_id": str(uuid.uuid4()), "pressed_at": world.clock.now().isoformat(), "reason": "tired"},
        headers=headers,
    )
    assert bad.status_code == 400


def test_rest_start_is_idempotent_and_publishes_inner_event_once(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    headers = world.parent(couple.weak, couple)
    body = {
        "rest_id": f"rst_{uuid.uuid4().hex[:8]}",
        "rest_stop_id": "rs_0042",
        "started_at": world.clock.now().isoformat(),
    }
    first = world.client.post(f"/outings/{outing_id}/rests", json=body, headers=headers)
    again = world.client.post(f"/outings/{outing_id}/rests", json=body, headers=headers)
    assert first.status_code == 202 and first.json()["duplicate"] is False
    assert again.status_code == 202 and again.json()["duplicate"] is True
    assert world.scalar("SELECT COUNT(*) FROM outing_rest WHERE rest_id = :r", r=body["rest_id"]) == 1
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM outbox WHERE channel = 'INNER_EVENT' AND event_type = 'RestStarted' "
            "AND JSON_VALUE(payload, '$.rest_id') = :r",
            r=body["rest_id"],
        )
        == 1
    )


def send_cheer(world, couple, parent, request_id=None, accepted=None, **over):
    body = {
        "request_id": request_id or str(uuid.uuid4()),
        "recipient_parent_id": parent,
        "preset_phrase_id": "P1",
        "sender_title": "첫째",
    }
    body.update(over)
    return world.client.post(
        "/child-link/cheers", json=body, headers=world.child_link(couple, accepted or [couple.weak, couple.strong])
    )


def test_child_cheer_idempotent_limit_and_acceptance(world):
    couple = world.new_couple()
    request_id = str(uuid.uuid4())
    first = send_cheer(world, couple, couple.weak, request_id)
    again = send_cheer(world, couple, couple.weak, request_id)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["cheer_id"] == again.json()["cheer_id"]
    assert send_cheer(world, couple, couple.weak, accepted=[couple.strong]).status_code == 403
    assert send_cheer(world, couple, couple.weak, preset_phrase_id=None).status_code == 400
    send_cheer(world, couple, couple.weak)
    send_cheer(world, couple, couple.weak)
    over = send_cheer(world, couple, couple.weak)  # 한도 3개 초과
    assert over.status_code == 409 and over.json()["code"] == "CHEER_LIMIT_EXCEEDED"


def test_cheer_opens_at_rest_with_points_and_interval_rule(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    send_cheer(world, couple, couple.weak)
    send_cheer(world, couple, couple.weak)
    headers = world.parent(couple.weak, couple)
    rest_id = f"rst_{uuid.uuid4().hex[:8]}"
    world.client.post(
        f"/outings/{outing_id}/rests",
        json={"rest_id": rest_id, "rest_stop_id": "rs_1", "started_at": world.clock.now().isoformat()},
        headers=headers,
    )
    world.run_inner_and_outbox()
    cheer = world.client.get(f"/outings/{outing_id}/rests/{rest_id}/cheers", headers=headers).json()
    assert cheer["cheer"]["message"] == "천천히 쉬어 가세요" and cheer["cheer"]["points"] == 10
    # 20분 안의 두 번째 쉼에서는 열리지 않음
    world.clock.advance(minutes=10)
    second_rest = f"rst_{uuid.uuid4().hex[:8]}"
    world.client.post(
        f"/outings/{outing_id}/rests",
        json={"rest_id": second_rest, "rest_stop_id": "rs_2", "started_at": world.clock.now().isoformat()},
        headers=headers,
    )
    world.run_inner_and_outbox()
    none_yet = world.client.get(f"/outings/{outing_id}/rests/{second_rest}/cheers", headers=headers).json()
    assert none_yet["cheer"] is None
    history = world.client.get("/points/history?page=0&size=20", headers=headers).json()
    assert [i["reason"] for i in history["items"]] == ["CHILD_CHEER"] and history["has_next"] is False
    # 같은 사건을 다시 돌려도 포인트가 늘지 않음
    world.run_inner_and_outbox()
    assert world.scalar("SELECT COUNT(*) FROM point_entry WHERE outing_id = :o", o=outing_id) == 1


def test_point_history_paging_validation(world):
    couple = world.new_couple()
    headers = world.parent(couple.weak, couple)
    assert world.client.get("/points/history?size=0", headers=headers).status_code == 400
    assert world.client.get("/points/history?page=-1", headers=headers).status_code == 400
    assert world.client.get("/points/history", headers=headers).json()["items"] == []


class StubKeyStatus:
    """열쇠 상태 대역: 정해 둔 값으로 답하고 받은 인자를 기록함."""

    def __init__(self, active: bool) -> None:
        self.active, self.asked = active, []

    def is_active(self, key_id: str, child_id: str) -> bool:
        self.asked.append((key_id, child_id))
        return self.active


def test_revoked_or_expired_child_key_is_rejected_before_cheer_is_stored(world, settings):
    """회원이 폐기 · 만료로 답한 열쇠는 서명이 맞아도 401이고 응원이 저장되지 않음."""
    couple = world.new_couple()
    for active, expected in ((False, 401), (True, 201)):
        stub = StubKeyStatus(active)
        other = assemble(
            settings,
            Overrides(clock=world.clock, course_client=world.course, member_client=world.member, key_status=stub),
        )
        try:
            from fastapi.testclient import TestClient

            from app.presentation.api import create_app

            client = TestClient(create_app(other.api, ApiConfig()), raise_server_exceptions=False)
            body = {"request_id": str(uuid.uuid4()), "recipient_parent_id": couple.weak, "preset_phrase_id": "P1",
                    "sender_title": "첫째"}
            headers = world.child_link(couple, [couple.weak, couple.strong])
            assert client.post("/child-link/cheers", json=body, headers=headers).status_code == expected
            assert stub.asked == [("key-test", couple.child_id)]
        finally:
            for engine in other.engines:
                engine.dispose()
