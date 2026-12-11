"""moto(SQS · SNS · S3)와 MariaDB 어댑터 통합 시험."""

import json
import uuid

import boto3
import httpx
import pytest
from botocore.config import Config

from app.application.models.common import DependencyUnavailableError
from app.infrastructure.s3_photo_storage import S3PhotoStorage
from app.infrastructure.sqs_queues import SqsLocationQueue

pytestmark = pytest.mark.integration


def aws(settings, service):
    return boto3.client(service, region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)


def test_location_queue_roundtrip_and_ping(world, settings):
    queue = SqsLocationQueue(aws(settings, "sqs"), settings.location_queue_url)
    marker = uuid.uuid4().hex
    assert queue.ping() is True
    queue.enqueue({"marker": marker})
    found = None
    for _ in range(5):
        for handle, body in queue.receive(10, 0):
            if body.get("marker") == marker:
                found = handle
            else:
                queue.delete(handle)
        if found:
            break
    assert found
    queue.delete(found)


def test_queue_failures_become_dependency_unavailable(settings):
    broken = SqsLocationQueue(aws(settings, "sqs"), settings.location_queue_url + "-missing")
    assert broken.ping() is False
    with pytest.raises(DependencyUnavailableError):
        broken.enqueue({"a": 1})
    with pytest.raises(DependencyUnavailableError):
        broken.receive(1, 0)


def test_sns_envelope_is_unwrapped_by_queue_reader(settings):
    sqs = aws(settings, "sqs")
    url = sqs.create_queue(QueueName=f"it-env-{uuid.uuid4().hex[:8]}")["QueueUrl"]
    try:
        inner = {"event_type": "X", "event_id": "1"}
        sqs.send_message(QueueUrl=url, MessageBody=json.dumps({"Type": "Notification", "Message": json.dumps(inner)}))
        got = SqsLocationQueue(sqs, url).receive(1, 0)
        assert got and got[0][1] == inner
        sqs.send_message(QueueUrl=url, MessageBody="not json")
        bad = SqsLocationQueue(sqs, url).receive(5, 0)
        assert any("_unparsable" in body for _, body in bad)
    finally:
        sqs.delete_queue(QueueUrl=url)


def test_photo_storage_presigned_upload_view_and_exists(settings):
    storage = S3PhotoStorage(aws(settings, "s3"), settings.photo_bucket, settings.photo_key_prefix)
    key = f"it/{uuid.uuid4().hex}.jpg"
    assert storage.exists(key) is None
    put = httpx.put(
        storage.upload_url(key, "image/jpeg", 5, 60), content=b"12345", headers={"Content-Type": "image/jpeg"}
    )
    assert put.status_code == 200
    assert storage.exists(key) == 5
    assert httpx.get(storage.view_url(key, 60)).content == b"12345"


def test_photo_storage_unreachable_endpoint_is_unavailable(settings):
    client = boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url="http://127.0.0.1:9",
        config=Config(connect_timeout=1, retries={"max_attempts": 0}),
    )
    with pytest.raises(DependencyUnavailableError):
        S3PhotoStorage(client, settings.photo_bucket, "p/").exists("a")


def test_readiness_endpoint_reports_ready_with_real_backing_services(world):
    res = world.client.get("/ready")
    assert res.status_code == 200 and res.json()["status"] == "READY"
    assert world.client.get("/health").json()["status"] == "UP"


def test_config_reader_serves_cached_values_and_rejects_missing_keys(world):
    snap = world.workers.config.get_snapshot(["location.retention_days", "cheer.preset_phrases"])
    assert snap.int_value("location.retention_days") == 90 and snap.value("cheer.preset_phrases")["P1"]
    with pytest.raises(DependencyUnavailableError):
        world.workers.config.get_snapshot(["no.such.key"])


def test_retention_cleanup_removes_old_sent_outbox_rows(world):
    from sqlalchemy import text

    with world.db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO outbox (event_id, event_type, occurred_at, channel, payload, status, sent_at) "
                "VALUES (:e, 'X', '2026-01-01 00:00:00', 'SERVICE_EVENT', '{}', 'SENT', '2026-01-01 00:00:00')"
            ),
            {"e": str(uuid.uuid4())},
        )
    counts = world.workers.schedule.cleanup.run_once()
    assert sum(counts.values()) >= 1


def test_nightly_creates_future_partitions_and_is_repeatable(world):
    first = world.workers.schedule.nightly.run_once()
    second = world.workers.schedule.nightly.run_once()
    assert second["partitions_created"] == 0 and {"finalized", "deleted"} <= set(first)
