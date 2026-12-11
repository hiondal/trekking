"""E-2 동의 철회(SNS → SQS) · 운영자 위치 요청 · E-5 아웃박스 발행 · 안쪽 사건 통합 시험."""

import json
import time
import uuid

import boto3
import pytest

from tests.integration.flow import points, walking_outing
from tests.integration.test_finish_record import ended_outing

pytestmark = pytest.mark.integration


def seed_points(world, couple, outing_id):
    for person in (couple.weak, couple.strong):
        world.client.post(
            f"/outings/{outing_id}/locations",
            json={"points": points(1, 2, world)},
            headers=world.parent(person, couple),
        )
    for _ in range(2):
        world.workers.location_consumer.run_once()
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 2
    assert world.location_count(person_id=couple.strong, outing_id=outing_id) == 2


def publish_e2(world, settings, couple, person, withdrawal_type="WITHDRAWAL", event_id=None):
    sns = boto3.client("sns", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    event = {
        "event_id": event_id or str(uuid.uuid4()),
        "event_type": "CoupleConsentWithdrawn",
        "schema_version": 1,
        "occurred_at": world.clock.now().isoformat(),
        "couple_id": couple.couple_id,
        "pseudonym_id": f"ps_{uuid.uuid4().hex[:8]}",
        "target_person_id": person,
        "withdrawal_type": withdrawal_type,
        "consent_version": 5,
    }
    sns.publish(
        TopicArn=settings.event_topic_arn,
        Message=json.dumps(event),
        MessageAttributes={"event_type": {"DataType": "String", "StringValue": "CoupleConsentWithdrawn"}},
    )
    return event


def consume_until(world, predicate, tries=10):
    for _ in range(tries):
        world.workers.subscription_consumer.run_once()
        if predicate():
            return True
        time.sleep(0.3)
    return False


def test_e2_via_sns_sqs_deletes_only_that_persons_points_and_stops_collection(world, settings):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    seed_points(world, couple, outing_id)
    event = publish_e2(world, settings, couple, couple.weak)
    assert consume_until(world, lambda: world.location_count(person_id=couple.weak, outing_id=outing_id) == 0)
    assert world.location_count(person_id=couple.strong, outing_id=outing_id) == 2  # 배우자 몫은 그대로
    stopped = world.scalar(
        "SELECT collection_stopped_at FROM outing_participant WHERE outing_id = :o AND person_id = :p",
        o=outing_id,
        p=couple.weak,
    )
    assert stopped is not None
    assert world.scalar("SELECT COUNT(*) FROM processed_event WHERE event_id = :e", e=event["event_id"]) == 1
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM location_audit WHERE person_id = :p "
            "AND kind IN ('DESTROYED', 'CONSENT_WITHDRAWN', 'COLLECTION_STOP')",
            p=couple.weak,
        )
        >= 1
    )
    # 철회 뒤 같은 사람이 보낸 점은 저장되지 않음
    world.client.post(
        f"/outings/{outing_id}/locations",
        json={"points": points(50, 1, world)},
        headers=world.parent(couple.weak, couple),
    )
    world.workers.location_consumer.run_once()
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 0


def test_e2_duplicate_event_is_processed_once(world, settings):
    couple = world.new_couple()
    walking_outing(world, couple)
    event_id = str(uuid.uuid4())
    publish_e2(world, settings, couple, couple.weak, event_id=event_id)
    publish_e2(world, settings, couple, couple.weak, event_id=event_id)
    consume_until(world, lambda: False, tries=4)
    assert world.scalar("SELECT COUNT(*) FROM processed_event WHERE event_id = :e", e=event_id) == 1
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM schedule_job WHERE person_id = :p AND kind = 'RETENTION_DELETE'", p=couple.weak
        )
        <= 1
    )


def test_e2_non_location_withdrawal_keeps_points(world, settings):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    seed_points(world, couple, outing_id)
    event = publish_e2(world, settings, couple, couple.weak, "FITNESS_CONSENT_WITHDRAWAL")
    consume_until(
        world,
        lambda: world.scalar("SELECT COUNT(*) FROM processed_event WHERE event_id = :e", e=event["event_id"]) == 1,
    )
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 2


def test_other_event_types_on_subscription_queue_are_dropped(world, settings):
    sqs = boto3.client("sqs", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    sqs.send_message(QueueUrl=settings.subscription_queue_url, MessageBody=json.dumps({"event_type": "SomethingElse"}))
    assert world.workers.subscription_consumer.run_once() == 1


def admin_post(world, roles, body):
    return world.client.post("/admin/location-requests", json=body, headers=world.admin(roles))


def test_admin_requires_rights_handler_role_and_valid_body(world):
    forbidden = admin_post(
        world,
        ["VIEWER"],
        {"request_type": "BULK_DELETE_EXPIRED", "rights_request_id": "rr_1", "base_date": "2026-12-01"},
    )
    assert forbidden.status_code == 403 and forbidden.json()["code"] == "FORBIDDEN"
    assert admin_post(world, ["RIGHTS_HANDLER"], {"request_type": "NOPE", "rights_request_id": "x"}).status_code == 400
    missing = admin_post(
        world, ["RIGHTS_HANDLER"], {"request_type": "DELETE_LOCATION_HISTORY", "rights_request_id": "x"}
    )
    assert missing.status_code == 400
    assert world.client.post("/admin/location-requests", json={}).status_code == 401


def test_admin_delete_history_logs_first_and_deletes_only_target(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    seed_points(world, couple, outing_id)
    before = world.scalar("SELECT COUNT(*) FROM admin_action_log")
    rr = f"rr_{uuid.uuid4().hex[:8]}"
    res = admin_post(
        world,
        ["RIGHTS_HANDLER"],
        {"request_type": "DELETE_LOCATION_HISTORY", "person_id": couple.weak, "rights_request_id": rr},
    )
    assert res.status_code == 200
    assert res.json()["processed_count"] == 2 and res.json()["rights_request_id"] == rr
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 0
    assert world.location_count(person_id=couple.strong, outing_id=outing_id) == 2
    assert world.scalar("SELECT COUNT(*) FROM admin_action_log") == before + 1


def test_admin_withdraw_consent_marks_and_audits(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    seed_points(world, couple, outing_id)
    res = admin_post(
        world,
        ["RIGHTS_HANDLER"],
        {"request_type": "WITHDRAW_LOCATION_CONSENT", "person_id": couple.weak, "rights_request_id": "rr_w"},
    )
    assert res.status_code == 200
    assert world.scalar(
        "SELECT consent_withdrawn_at FROM outing_participant WHERE outing_id = :o AND person_id = :p",
        o=outing_id,
        p=couple.weak,
    )
    assert world.location_count(person_id=couple.weak, outing_id=outing_id) == 0


def test_admin_bulk_delete_and_disable_memory_map(world):
    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    bulk = admin_post(
        world,
        ["RIGHTS_HANDLER"],
        {"request_type": "BULK_DELETE_EXPIRED", "rights_request_id": "rr_b", "base_date": "2026-12-01"},
    )
    assert bulk.status_code == 200 and bulk.json()["request_type"] == "BULK_DELETE_EXPIRED"
    off = admin_post(
        world,
        ["RIGHTS_HANDLER"],
        {
            "request_type": "DISABLE_MEMORY_MAP",
            "person_id": couple.weak,
            "outing_id": outing_id,
            "rights_request_id": "rr_m",
        },
    )
    assert off.status_code == 200


def test_audit_and_admin_tables_are_append_only(world):
    import sqlalchemy.exc as exc
    from sqlalchemy import text

    with pytest.raises(exc.DBAPIError):
        with world.db.begin() as conn:
            conn.execute(text("DELETE FROM location_audit LIMIT 1"))
    with pytest.raises(exc.DBAPIError):
        with world.db.begin() as conn:
            conn.execute(text("UPDATE admin_action_log SET operator_id = 'x' LIMIT 1"))


def test_location_table_not_reachable_with_app_account(world):
    import sqlalchemy.exc as exc
    from sqlalchemy import text

    with pytest.raises(exc.DBAPIError):
        with world.db.connect() as conn:
            conn.execute(text("SELECT COUNT(*) FROM location_point"))


def test_outbox_relay_publishes_service_events_to_sns_with_filterable_attribute(world, settings):
    sqs = boto3.client("sqs", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    sns = boto3.client("sns", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    queue_url = sqs.create_queue(QueueName=f"it-probe-{uuid.uuid4().hex[:8]}")["QueueUrl"]
    arn = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    sub = sns.subscribe(
        TopicArn=settings.event_topic_arn, Protocol="sqs", Endpoint=arn, Attributes={"RawMessageDelivery": "true"}
    )["SubscriptionArn"]
    try:
        couple = world.new_couple()
        outing_id = ended_outing(world, couple)
        world.run_inner_and_outbox()
        world.client.post(f"/outings/{outing_id}/likes", headers=world.parent(couple.weak, couple))
        assert world.workers.event_relay.run_once(100) >= 1
        received: list[dict] = []
        for _ in range(5):
            for m in sqs.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10, WaitTimeSeconds=0).get(
                "Messages", []
            ):
                received.append(json.loads(m["Body"]))
            if any(e["event_type"] == "CourseLiked" for e in received):
                break
            time.sleep(0.3)
        liked = [e for e in received if e["event_type"] == "CourseLiked" and e["outing_id"] == outing_id]
        assert len(liked) == 1 and {"event_id", "schema_version", "occurred_at"} <= set(liked[0])
        assert world.scalar("SELECT status FROM outbox WHERE event_id = :e", e=liked[0]["event_id"]) == "SENT"
    finally:
        sns.unsubscribe(SubscriptionArn=sub)
        sqs.delete_queue(QueueUrl=queue_url)


def test_outbox_relay_failure_counts_attempts_then_marks_failed(world, monkeypatch):
    from app.application.models.common import DependencyUnavailableError

    couple = world.new_couple()
    outing_id = ended_outing(world, couple)
    world.run_inner_and_outbox()
    world.client.post(f"/outings/{outing_id}/likes", headers=world.parent(couple.weak, couple))

    def boom(record):
        raise DependencyUnavailableError("sns down")

    monkeypatch.setattr(world.workers.event_relay.publisher, "publish", boom)
    for _ in range(5):
        world.workers.event_relay.run_once(100)
    row = world.rows(
        "SELECT status, attempt_count FROM outbox WHERE event_type = 'CourseLiked' "
        "AND JSON_VALUE(payload, '$.outing_id') = :o",
        o=outing_id,
    )[0]
    assert row[0] == "FAILED" and row[1] == 5


def test_push_failure_marks_failed_and_creates_fallback_once(world):
    couple = world.new_couple()
    outing_id = walking_outing(world, couple)
    world.push.fail = True
    world.workers.push_dispatch.run_once(100)
    world.workers.push_dispatch.run_once(100)  # 다시 돌려도 대체 알림은 한 번
    failed = world.scalar(
        "SELECT COUNT(*) FROM outbox WHERE channel = 'DELIVERY_JOB' AND status = 'FAILED' "
        "AND event_type <> 'PushFallback' "
        "AND JSON_VALUE(payload, '$.outing_id') = :o",
        o=outing_id,
    )
    fallback = world.scalar(
        "SELECT COUNT(*) FROM outbox WHERE event_type = 'PushFallback' AND JSON_VALUE(payload, '$.outing_id') = :o",
        o=outing_id,
    )
    assert failed >= 1 and fallback == failed


def test_push_success_sends_each_notification_exactly_once(world):
    couple = world.new_couple()
    walking_outing(world, couple)
    world.workers.push_dispatch.run_once(100)
    world.workers.push_dispatch.run_once(100)
    ids = [m.notification_id for m in world.push.sent]
    assert ids and len(ids) == len(set(ids))
