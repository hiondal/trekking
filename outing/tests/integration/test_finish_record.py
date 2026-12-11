"""마침 · 무응답 중단 · 기록 저장 · 결과 · 후기 · 사진 · 질문 · 좋아요 · 추억 통합 시험."""

import uuid

import httpx
import pytest
from sqlalchemy import text

from tests.integration.flow import points, walking_outing

pytestmark = pytest.mark.integration


def finish_body(world, finish_type="ARRIVAL", request_id=None, walked=95, distance=4200, rests=3):
    return {
        "finish_request_id": request_id or str(uuid.uuid4()),
        "finish_type": finish_type,
        "finished_at": world.clock.now().isoformat(),
        "measured": {"walked_minutes": walked, "distance_meters": distance, "rest_count": rests},
    }


def finish(world, couple, person, outing_id, **kw):
    return world.client.post(
        f"/outings/{outing_id}/finish", json=finish_body(world, **kw), headers=world.parent(person, couple)
    )


def ended_outing(world, couple, finish_type="ARRIVAL"):
    """두 분이 마친 나들이(기록은 아직 저장 전)."""
    outing_id = walking_outing(world, couple)
    world.clock.advance(minutes=95)
    assert finish(world, couple, couple.weak, outing_id, finish_type=finish_type).status_code == 200
    assert finish(world, couple, couple.strong, outing_id, finish_type=finish_type).status_code == 200
    return outing_id


def test_first_finisher_keeps_outing_open_and_last_closes_it(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.clock.advance(minutes=90)
    first = finish(world, couple, couple.weak, outing_id)
    assert first.status_code == 200
    assert first.json()["participant_status"] == "FINISHED" and first.json()["outing_closed"] is False
    last = finish(world, couple, couple.strong, outing_id)
    assert last.json()["outing_closed"] is True and last.json()["outing_status"] == "ENDED"
    assert world.scalar("SELECT status FROM outing WHERE outing_id = :o", o=outing_id) == "ENDED"
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM outbox WHERE event_type = 'WalkEnded' AND JSON_VALUE(payload, '$.outing_id') = :o",
            o=outing_id,
        )
        == 1
    )
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM location_audit WHERE outing_id = :o AND kind = 'COLLECTION_STOP'", o=outing_id
        )
        == 2
    )


def test_same_finish_request_is_idempotent(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    request_id = str(uuid.uuid4())
    one = finish(world, couple, couple.weak, outing_id, request_id=request_id)
    two = finish(world, couple, couple.weak, outing_id, request_id=request_id)
    assert one.status_code == two.status_code == 200
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM location_audit WHERE outing_id = :o AND kind = 'COLLECTION_STOP'", o=outing_id
        )
        == 1
    )


def test_midway_finish_is_not_completed_to_end(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple, "MIDWAY")
    world.run_inner_and_outbox()
    result = world.client.get(f"/outings/{outing_id}/result", headers=world.parent(couple.weak, couple))
    assert result.status_code == 200
    assert result.json()["finish_type"] == "MIDWAY" and result.json()["completed_to_end"] is False


def test_result_is_202_until_record_saved_then_200(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    headers = world.parent(couple.weak, couple)
    pending = world.client.get(f"/outings/{outing_id}/result", headers=headers)
    assert pending.status_code == 202 and pending.json()["status"] == "SAVING"
    assert pending.headers["Retry-After"] == str(pending.json()["retry_after_seconds"])
    world.run_inner_and_outbox()
    done = world.client.get(f"/outings/{outing_id}/result", headers=headers)
    assert done.status_code == 200
    body = done.json()
    assert (body["walked_minutes"], body["distance_meters"], body["rest_count"]) == (95, 4200, 3)
    assert body["completed_to_end"] is True and body["finish_type"] == "ARRIVAL"
    world.run_inner_and_outbox()  # 사건을 다시 돌려도 기록은 1건
    assert world.scalar("SELECT COUNT(*) FROM outing_record WHERE outing_id = :o", o=outing_id) == 1


def test_result_while_partner_still_walking_is_202_waiting_for_partner(world):
    """I-19: 한 분만 마친 나들이는 아직 닫히지 않아 기록이 없음. 202는 '저장 중'이 아니라 배우자를 기다린다고 알림."""
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.clock.advance(minutes=40)
    assert finish(world, couple, couple.weak, outing_id).json()["outing_closed"] is False
    world.run_inner_and_outbox()
    headers = world.parent(couple.weak, couple)
    pending = world.client.get(f"/outings/{outing_id}/result", headers=headers)
    assert pending.status_code == 202 and pending.json()["status"] == "SAVING"
    assert pending.json()["message"] == "배우자가 마칠 때까지 기다려요"
    review = {"request_id": str(uuid.uuid4()), "message": "좋았어요", "rating": 5}
    assert world.client.put(f"/outings/{outing_id}/reviews/me", json=review, headers=headers).status_code == 404
    assert finish(world, couple, couple.strong, outing_id).json()["outing_closed"] is True
    saving = world.client.get(f"/outings/{outing_id}/result", headers=headers)
    assert saving.status_code == 202 and saving.json()["message"] == "기록을 저장하고 있어요"
    world.run_inner_and_outbox()
    assert world.client.get(f"/outings/{outing_id}/result", headers=headers).status_code == 200
    assert world.client.put(f"/outings/{outing_id}/reviews/me", json=review, headers=headers).status_code == 201


def test_finish_sets_location_expiry_90_days_after_end(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.client.post(
        f"/outings/{outing_id}/locations",
        json={"points": points(1, 2, world)},
        headers=world.parent(couple.weak, couple),
    )
    world.workers.location_consumer.run_once()
    world.clock.advance(minutes=60)
    finish(world, couple, couple.weak, outing_id)
    finish(world, couple, couple.strong, outing_id)
    with world.location_db.connect() as conn:
        expires = conn.execute(
            text("SELECT MIN(expires_on) FROM location_point WHERE person_id = :p"), {"p": couple.weak}
        ).scalar_one()
    assert str(expires) == "2027-03-12"  # 종료일(KST 12/12) + 90일


def test_review_create_update_points_once_and_validation(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    world.run_inner_and_outbox()
    headers = world.parent(couple.weak, couple)
    url = f"/outings/{outing_id}/reviews/me"
    first = world.client.put(
        url, json={"request_id": str(uuid.uuid4()), "message": "좋았어요", "rating": 5}, headers=headers
    )
    again = world.client.put(
        url, json={"request_id": str(uuid.uuid4()), "message": "정말 좋았어요", "rating": 4}, headers=headers
    )
    assert first.status_code == 201 and first.json()["created"] is True
    assert again.status_code == 200 and again.json()["created"] is False
    assert first.json()["review_id"] == again.json()["review_id"]
    world.run_inner_and_outbox()
    assert (
        world.scalar("SELECT COUNT(*) FROM point_entry WHERE outing_id = :o AND reason = 'WALK_REVIEW'", o=outing_id)
        == 1
    )
    long_text = world.client.put(url, json={"request_id": str(uuid.uuid4()), "message": "가" * 101}, headers=headers)
    assert long_text.status_code == 400
    stranger = world.new_couple()
    assert (
        world.client.put(
            url, json={"request_id": str(uuid.uuid4()), "message": "x"}, headers=world.parent(stranger.weak, stranger)
        ).status_code
        == 404
    )


def test_photo_upload_key_register_and_rules(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    world.run_inner_and_outbox()
    headers = world.parent(couple.weak, couple)
    photo_id = f"ph_{uuid.uuid4().hex[:8]}"
    key = world.client.post(
        f"/outings/{outing_id}/photos/upload-keys",
        json={"photo_id": photo_id, "file_size_bytes": 11, "content_type": "image/jpeg"},
        headers=headers,
    )
    assert key.status_code == 200
    body = key.json()
    # 파일이 아직 없으면 등록할 수 없음
    missing = world.client.post(
        f"/outings/{outing_id}/photos", json={"photo_id": photo_id, "photo_key": body["photo_key"]}, headers=headers
    )
    assert missing.status_code in (404, 409, 400)
    upload = httpx.put(body["upload_url"], content=b"hello world", headers={"Content-Type": "image/jpeg"})
    assert upload.status_code == 200, upload.text
    ok = world.client.post(
        f"/outings/{outing_id}/photos", json={"photo_id": photo_id, "photo_key": body["photo_key"]}, headers=headers
    )
    assert ok.status_code == 201 and ok.json()["registered_count"] == 1
    too_big = world.client.post(
        f"/outings/{outing_id}/photos/upload-keys",
        json={"photo_id": "big", "file_size_bytes": 99_999_999, "content_type": "image/jpeg"},
        headers=headers,
    )
    assert too_big.status_code == 400 and too_big.json()["code"] == "INVALID_REQUEST"  # 명세 상한 1,048,576바이트
    bad_type = world.client.post(
        f"/outings/{outing_id}/photos/upload-keys",
        json={"photo_id": "x", "file_size_bytes": 10, "content_type": "image/gif"},
        headers=headers,
    )
    assert bad_type.status_code == 400
    world.run_inner_and_outbox()
    assert world.scalar("SELECT COUNT(*) FROM point_entry WHERE outing_id = :o AND reason = 'PHOTO'", o=outing_id) == 1


def test_survey_first_answer_kept_and_event_published_once(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    world.run_inner_and_outbox()
    headers = world.parent(couple.weak, couple)
    answer = {"skipped": False, "walked_together_to_end": True, "held_back": False, "satisfaction": 5}
    first = world.client.post(f"/outings/{outing_id}/survey-answers", json=answer, headers=headers)
    second = world.client.post(
        f"/outings/{outing_id}/survey-answers", json={**answer, "satisfaction": 1}, headers=headers
    )
    assert first.status_code == 201 and first.json()["first_answer_kept"] is False  # 처음 답은 새로 저장
    assert second.status_code == 201 and second.json()["first_answer_kept"] is True
    assert world.scalar("SELECT COUNT(*) FROM survey_answer WHERE outing_id = :o", o=outing_id) == 1
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM outbox WHERE event_type = 'SurveyAnswered' "
            "AND JSON_VALUE(payload, '$.outing_id') = :o",
            o=outing_id,
        )
        == 1
    )
    assert (
        world.client.post(
            f"/outings/{outing_id}/survey-answers", json={"skipped": False, "satisfaction": 9}, headers=headers
        ).status_code
        == 400
    )


def test_course_like_is_idempotent_and_publishes_event(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    world.run_inner_and_outbox()
    headers = world.parent(couple.weak, couple)
    first = world.client.post(f"/outings/{outing_id}/likes", headers=headers)
    second = world.client.post(f"/outings/{outing_id}/likes", headers=headers)
    assert first.status_code == 201 and first.json()["created"] is True
    assert second.status_code == 200 and second.json()["created"] is False
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM outbox WHERE event_type = 'CourseLiked' AND JSON_VALUE(payload, '$.outing_id') = :o",
            o=outing_id,
        )
        == 1
    )


def test_memory_summary_detail_and_route(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.client.post(
        f"/outings/{outing_id}/locations",
        json={"points": points(1, 3, world)},
        headers=world.parent(couple.weak, couple),
    )
    world.workers.location_consumer.run_once()
    world.clock.advance(minutes=90)
    finish(world, couple, couple.weak, outing_id)
    finish(world, couple, couple.strong, outing_id)
    world.run_inner_and_outbox()
    headers = world.parent(couple.weak, couple)
    world.client.put(
        f"/outings/{outing_id}/reviews/me",
        json={"request_id": str(uuid.uuid4()), "message": "좋았어요", "rating": 5},
        headers=headers,
    )
    summary = world.client.get("/memories?limit=5", headers=headers).json()
    assert summary["outings"][0]["outing_id"] == outing_id and summary["outings"][0]["cover_type"] in (
        "REVIEW",
        "PHOTO",
        "COURSE_PHOTO",
    )
    detail = world.client.get(f"/memories/{outing_id}", headers=headers).json()
    assert detail["rest_count"] == 3 and detail["reviews"][0]["writer"] == "ME"
    route = world.client.get(f"/memories/{outing_id}/route", headers=headers).json()
    assert route["available"] is True and len(route["route"]) >= 1 and "lat" in route["route"][0]
    assert world.client.get("/memories?limit=0", headers=headers).status_code == 400
    stranger = world.new_couple()
    assert world.client.get(f"/memories/{outing_id}", headers=world.parent(stranger.weak, stranger)).status_code == 404


def test_memory_map_enable_extends_retention(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    res = world.client.post(f"/outings/{outing_id}/memory-map", headers=world.parent(couple.weak, couple))
    assert res.status_code == 200
    assert res.json()["retention_until"] == "2027-12-12"  # 종료일 + 365일


def test_inactivity_question_then_still_walking_cancels_stop(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.clock.advance(minutes=61)
    assert world.workers.schedule.inactivity.ask_inactive(50) >= 1
    states = {r[0] for r in world.rows("SELECT status FROM outing_participant WHERE outing_id = :o", o=outing_id)}
    assert states == {"CHECKING"}
    answer = world.client.post(f"/outings/{outing_id}/still-walking", headers=world.parent(couple.weak, couple))
    assert answer.status_code == 200 and answer.json()["participant_status"] == "WALKING"
    world.clock.advance(minutes=11)
    world.workers.schedule.inactivity.stop_unresponsive(50)
    status = {
        r[0]: r[1]
        for r in world.rows("SELECT person_id, status FROM outing_participant WHERE outing_id = :o", o=outing_id)
    }
    assert status[couple.weak] == "WALKING" and status[couple.strong] == "STOPPED"  # 답한 분은 계속, 무응답은 중단


def test_no_response_stops_both_and_outing_ends_as_stopped(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.clock.advance(minutes=61)
    world.workers.schedule.inactivity.ask_inactive(50)
    world.clock.advance(minutes=11)
    world.workers.schedule.inactivity.stop_unresponsive(50)
    assert world.scalar("SELECT status FROM outing WHERE outing_id = :o", o=outing_id) == "STOPPED"
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM outbox WHERE event_type = 'WalkStopped' AND JSON_VALUE(payload, '$.outing_id') = :o",
            o=outing_id,
        )
        == 1
    )
    world.run_inner_and_outbox()
    result = world.client.get(f"/outings/{outing_id}/result", headers=world.parent(couple.weak, couple))
    assert result.status_code == 200 and result.json()["finish_type"] == "NO_RESPONSE"


def test_location_notices_listed_and_marked_seen(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    headers = world.parent(couple.strong, couple)
    listed = world.client.get("/outings/location-notices", headers=headers)
    assert listed.status_code == 200 and "notices" in listed.json()
    seen = world.client.post(f"/outings/{outing_id}/location-notice/seen", headers=headers)
    assert seen.status_code == 200 and "recorded" in seen.json()
