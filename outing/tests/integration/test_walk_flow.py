"""함께 걷기 시작 · 준비 · 상태 조회(G-3) · 화면 알림(G-2) 통합 시험."""

import uuid

import pytest

from tests.integration.flow import ready_body, start_body, walking_outing

pytestmark = pytest.mark.integration


def test_start_creates_waiting_outing_and_notifies_partner(world):
    couple = world.new_couple()
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert res.status_code == 201
    body = res.json()
    assert (body["result"], body["status"], body["departure_check"]) == ("CREATED", "WAITING_PARTNER", "CONFIRMED")
    assert world.scalar("SELECT status FROM outing WHERE outing_id = :o", o=body["outing_id"]) == "WAITING_PARTNER"
    pending = world.scalar(
        "SELECT COUNT(*) FROM outbox WHERE channel = 'DELIVERY_JOB' AND JSON_VALUE(payload, '$.outing_id') = :o",
        o=body["outing_id"],
    )
    assert pending == 1  # 배우자에게만 참여 요청 알림


def test_same_start_request_returns_same_outing(world):
    couple = world.new_couple()
    body = start_body(couple)
    first = world.client.post("/outings", json=body, headers=world.parent(couple.weak, couple))
    again = world.client.post("/outings", json=body, headers=world.parent(couple.weak, couple))
    assert first.status_code == 201 and again.status_code in (200, 201)
    assert again.json()["outing_id"] == first.json()["outing_id"]
    assert again.status_code == 201 and again.json()["result"] == "CREATED"  # 같은 요청 번호 재전송은 처음과 같은 결과
    assert world.scalar("SELECT COUNT(*) FROM outing WHERE couple_id = :c", c=couple.couple_id) == 1


def test_starter_with_new_request_id_is_guided_to_existing_outing(world):
    couple = world.new_couple()
    first = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    other = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert other.status_code == 200 and other.json()["result"] == "JOINED_EXISTING"
    assert other.json()["outing_id"] == first.json()["outing_id"]


def test_partner_start_joins_existing_outing(world):
    couple = world.new_couple()
    first = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    other = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.strong, couple))
    assert other.status_code == 200
    assert other.json()["result"] == "JOINED_EXISTING"
    assert other.json()["outing_id"] == first.json()["outing_id"]
    assert world.scalar("SELECT COUNT(*) FROM outing WHERE couple_id = :c", c=couple.couple_id) == 1


def test_course_down_falls_back_to_unverified(world):
    couple = world.new_couple()
    world.course.fail = True
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert res.status_code == 201
    assert res.json()["departure_check"] == "UNVERIFIED"


def test_blocked_course_returns_409(world):
    couple = world.new_couple()
    world.course.allowed, world.course.block_reason = False, "CONTROLLED"
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert res.status_code == 409
    assert res.json()["code"] == "COURSE_NOT_STARTABLE"
    assert world.scalar("SELECT COUNT(*) FROM outing WHERE couple_id = :c", c=couple.couple_id) == 0


def test_weather_warning_requires_confirmation_then_starts(world):
    couple = world.new_couple()
    world.course.weather_warning = True
    first = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert first.status_code == 200 and first.json()["result"] == "WEATHER_WARNING_CONFIRM_REQUIRED"
    assert world.scalar("SELECT COUNT(*) FROM outing WHERE couple_id = :c", c=couple.couple_id) == 0
    second = world.client.post(
        "/outings",
        json=start_body(couple, weather_warning_acknowledged=True),
        headers=world.parent(couple.weak, couple),
    )
    assert second.status_code == 201 and second.json()["weather_warning"] is True


def test_member_down_returns_503(world):
    couple = world.new_couple()
    world.member.fail = True
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert res.status_code == 503
    assert res.json()["code"] == "TEMPORARILY_UNAVAILABLE"


def test_invalid_pacesetter_is_400(world):
    couple = world.new_couple()
    res = world.client.post(
        "/outings", json=start_body(couple, pacesetter_person_id="stranger"), headers=world.parent(couple.weak, couple)
    )
    assert res.status_code == 400


def test_invitations_list_only_for_partner(world):
    couple = world.new_couple()
    world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    mine = world.client.get("/outings/invitations", headers=world.parent(couple.weak, couple))
    partner = world.client.get("/outings/invitations", headers=world.parent(couple.strong, couple))
    assert mine.json()["invitations"] == []
    assert len(partner.json()["invitations"]) == 1


def test_both_ready_starts_with_same_time_and_policy(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    status = world.client.get(f"/outings/{outing_id}", headers=world.parent(couple.weak, couple)).json()
    assert status["status"] == "IN_PROGRESS"
    assert {p["status"] for p in status["participants"]} == {"WALKING"}
    assert {p["relation"] for p in status["participants"]} == {"ME", "PARTNER"}
    policy = world.scalar("SELECT policy FROM outing WHERE outing_id = :o", o=outing_id)
    assert "location.interval_seconds" in policy
    audit = world.scalar(
        "SELECT COUNT(*) FROM location_audit WHERE outing_id = :o AND kind = 'COLLECTION_START'", o=outing_id
    )
    assert audit == 2


def test_waiting_until_partner_ready(world):
    couple = world.new_couple()
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    outing_id = res.json()["outing_id"]
    first = world.client.post(
        f"/outings/{outing_id}/readiness", json=ready_body(), headers=world.parent(couple.weak, couple)
    )
    assert first.status_code == 200 and first.json()["status"] != "IN_PROGRESS"
    assert first.json()["started_at"] is None


def test_other_couple_cannot_read_status(world):
    couple, stranger = world.new_couple(), world.new_couple()
    outing_id = walking_outing(world, couple)
    res = world.client.get(f"/outings/{outing_id}", headers=world.parent(stranger.weak, stranger))
    assert res.status_code == 404
    assert res.json()["code"] == "OUTING_NOT_FOUND"


def test_unknown_outing_is_404_and_bad_id_is_400(world):
    couple = world.new_couple()
    headers = world.parent(couple.weak, couple)
    assert world.client.get(f"/outings/{uuid.uuid4()}", headers=headers).status_code == 404
    assert world.client.get("/outings/not-a-uuid", headers=headers).status_code == 400


def test_notifications_feed_and_receipt(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.workers.push_dispatch.run_once(100)
    feed = world.client.get(f"/outings/{outing_id}/notifications", headers=world.parent(couple.weak, couple))
    assert feed.status_code == 200
    items = feed.json()["items"]
    assert items and all(set(i) >= {"notification_id", "notification_type", "message"} for i in items)
    note = items[0]["notification_id"]
    receipt = world.client.post(
        f"/notifications/{note}/receipt",
        json={"received_at": world.clock.now().isoformat()},
        headers=world.parent(couple.weak, couple),
    )
    assert receipt.status_code == 200 and receipt.json() == {"recorded": True}
    bad = world.client.get(f"/outings/{outing_id}/notifications?limit=0", headers=world.parent(couple.weak, couple))
    assert bad.status_code == 400
