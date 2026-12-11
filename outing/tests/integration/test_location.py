"""위치 받기 · 저장 · 잠깐 멈추기 · 떨어짐 보정 통합 시험."""

import time
import uuid
from datetime import timedelta

import boto3
import pytest

from app.application.models.common import DependencyUnavailableError
from tests.integration.flow import points, ready_body, start_body, walking_outing

pytestmark = pytest.mark.integration


def post_points(world, couple, person, outing_id, pts):
    return world.client.post(
        f"/outings/{outing_id}/locations", json={"points": pts}, headers=world.parent(person, couple)
    )


def test_ingest_returns_202_and_consumer_saves_each_point_once(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    batch = points(1, 3, world)
    first = post_points(world, couple, couple.weak, outing_id, batch)
    assert first.status_code == 202
    assert first.json()["accepted_count"] == 3 and first.json()["receipt_id"]
    post_points(world, couple, couple.weak, outing_id, batch)  # 같은 묶음 다시
    post_points(world, couple, couple.weak, outing_id, points(4, 1, world))
    handled = 0
    for _ in range(3):
        handled += world.workers.location_consumer.run_once()
    assert handled == 3
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 4  # 중복 저장 없음


def test_low_accuracy_point_is_saved_but_excluded_from_judgement(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    post_points(world, couple, couple.weak, outing_id, points(1, 1, world, accuracy=80.0))
    world.workers.location_consumer.run_once()
    with world.location_db.connect() as conn:
        from sqlalchemy import text

        row = conn.execute(
            text("SELECT excluded_from_judgement, active FROM location_point WHERE person_id = :p"), {"p": couple.weak}
        ).one()
    assert row[0] == 1 and row[1] == 1


def test_coordinates_are_not_stored_in_plain_text(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    post_points(world, couple, couple.weak, outing_id, points(1, 1, world))
    world.workers.location_consumer.run_once()
    from sqlalchemy import text

    with world.location_db.connect() as conn:
        cipher = conn.execute(
            text("SELECT coord_cipher FROM location_point WHERE person_id = :p"), {"p": couple.weak}
        ).scalar_one()
    assert b"37.5" not in bytes(cipher) and b"127.0" not in bytes(cipher)


def test_batch_size_limits_return_400(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    assert post_points(world, couple, couple.weak, outing_id, []).status_code == 400
    assert post_points(world, couple, couple.weak, outing_id, points(1, 1001, world)).status_code == 400


def test_queue_enqueue_failure_returns_503(world, monkeypatch):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)

    def boom(body):
        raise DependencyUnavailableError("queue down")

    monkeypatch.setattr(world.assembly.api.location_ingest.queue, "enqueue", boom)
    res = post_points(world, couple, couple.weak, outing_id, points(1, 1, world))
    assert res.status_code == 503 and res.json()["code"] == "TEMPORARILY_UNAVAILABLE"


def test_save_failure_keeps_message_and_second_try_stores_one(world, monkeypatch, settings):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    sqs = boto3.client("sqs", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    sqs.set_queue_attributes(QueueUrl=settings.location_queue_url, Attributes={"VisibilityTimeout": "1"})
    try:
        post_points(world, couple, couple.weak, outing_id, points(1, 1, world))
        store = world.workers.location_consumer.saver.location_store
        real_save = store.save_points
        calls = {"n": 0}

        def flaky(pts, expires):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient db error")
            return real_save(pts, expires)

        monkeypatch.setattr(store, "save_points", flaky)
        assert world.workers.location_consumer.run_once() == 0  # 삭제하지 않음
        assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 0
        time.sleep(1.5)  # 가시성 제한이 지나면 다시 받음
        assert world.workers.location_consumer.run_once() == 1
        assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 1
    finally:
        sqs.set_queue_attributes(QueueUrl=settings.location_queue_url, Attributes={"VisibilityTimeout": "30"})


def test_pause_window_points_are_dropped_until_resume(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    headers = world.parent(couple.weak, couple)
    start = world.clock.now()
    pause = world.client.post(
        f"/outings/{outing_id}/location-pause",
        json={"action": "PAUSE", "pressed_at": (start + timedelta(minutes=1)).isoformat()},
        headers=headers,
    )
    assert pause.status_code == 200 and pause.json()["paused"] is True
    resume = world.client.post(
        f"/outings/{outing_id}/location-pause",
        json={"action": "RESUME", "pressed_at": (start + timedelta(minutes=10)).isoformat()},
        headers=headers,
    )
    assert resume.json()["paused"] is False
    inside = points(10, 1, world)
    inside[0]["recorded_at"] = (start + timedelta(minutes=5)).isoformat()
    after = points(11, 1, world)
    after[0]["recorded_at"] = (start + timedelta(minutes=11)).isoformat()
    post_points(world, couple, couple.weak, outing_id, inside + after)
    world.workers.location_consumer.run_once()
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 1
    kinds = {r[0] for r in world.rows("SELECT kind FROM location_audit WHERE outing_id = :o", o=outing_id)}
    assert {"PAUSE", "RESUME"} <= kinds


def test_pause_unknown_outing_is_404_and_bad_action_is_400(world):
    couple = world.new_couple()
    headers = world.parent(couple.weak, couple)
    body = {"action": "PAUSE", "pressed_at": world.clock.now().isoformat()}
    assert world.client.post(f"/outings/{uuid.uuid4()}/location-pause", json=body, headers=headers).status_code == 404
    bad = world.client.post(f"/outings/{uuid.uuid4()}/location-pause", json={**body, "action": "STOP"}, headers=headers)
    assert bad.status_code == 400


def test_points_from_non_participant_or_before_start_are_not_saved(world):
    couple, stranger = world.new_couple(), world.new_couple()
    outing_id = walking_outing(world, couple)
    post_points(world, stranger, stranger.weak, outing_id, points(1, 2, world))
    early = points(5, 1, world)
    early[0]["recorded_at"] = (world.clock.now() - timedelta(hours=1)).isoformat()
    post_points(world, couple, couple.weak, outing_id, early)
    world.workers.location_consumer.run_once()
    world.workers.location_consumer.run_once()
    assert world.location_count(person_id=stranger.weak) == 0
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 0


def far_points(world, base_lat_shift: float):
    """약 1km 떨어진 점."""
    pts = points(1, 1, world)
    pts[0]["lat"] += base_lat_shift
    return pts


def start_visible_outing(world, couple):
    """판정 기준(약한 쪽)이 위치를 보이게 한 진행 중 나들이."""
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    outing_id = res.json()["outing_id"]
    world.client.post(
        f"/outings/{outing_id}/readiness", json=ready_body(visible=True), headers=world.parent(couple.weak, couple)
    )
    world.client.post(f"/outings/{outing_id}/readiness", json=ready_body(), headers=world.parent(couple.strong, couple))
    return outing_id


def test_separation_correction_sent_once_to_partner_only_when_visible(world):
    couple = world.new_couple()
    outing_id = start_visible_outing(world, couple)
    post_points(world, couple, couple.weak, outing_id, points(1, 1, world))
    post_points(world, couple, couple.strong, outing_id, far_points(world, 0.01))
    world.workers.location_consumer.run_once()
    world.workers.location_consumer.run_once()
    corrections = world.rows(
        "SELECT JSON_VALUE(payload, '$.recipient_person_id') FROM outbox "
        "WHERE channel = 'DELIVERY_JOB' AND JSON_VALUE(payload, '$.outing_id') = :o "
        "AND JSON_VALUE(payload, '$.notification_type') = 'POSITION_CORRECTED'",
        o=outing_id,
    )
    assert [r[0] for r in corrections] == [couple.strong]
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM location_audit WHERE outing_id = :o AND kind = 'PROVIDED_TO_PARTNER'", o=outing_id
        )
        == 1
    )


def test_no_correction_when_pacesetter_location_not_visible(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)  # 위치 보임 꺼짐
    post_points(world, couple, couple.weak, outing_id, points(1, 1, world))
    post_points(world, couple, couple.strong, outing_id, far_points(world, 0.01))
    world.workers.location_consumer.run_once()
    world.workers.location_consumer.run_once()
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM outbox WHERE JSON_VALUE(payload, '$.outing_id') = :o "
            "AND JSON_VALUE(payload, '$.notification_type') = 'POSITION_CORRECTED'",
            o=outing_id,
        )
        == 0
    )


def test_status_hides_partner_location_unless_visible(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    post_points(world, couple, couple.weak, outing_id, points(1, 1, world))
    world.workers.location_consumer.run_once()
    mine = world.client.get(f"/outings/{outing_id}", headers=world.parent(couple.weak, couple)).json()
    theirs = world.client.get(f"/outings/{outing_id}", headers=world.parent(couple.strong, couple)).json()
    me = next(p for p in mine["participants"] if p["relation"] == "ME")
    partner = next(p for p in theirs["participants"] if p["relation"] == "PARTNER")
    assert me["last_location_at"] is not None
    assert partner["last_location_at"] is None  # 보임이 꺼져 있어 숨김
