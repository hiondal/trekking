"""시험 정리가 실제 서비스(다른 나들이)의 대기 작업 · 대기열 메시지를 건드리지 않음.

배경: 개발 DB · 대기열을 시험과 실제 서비스가 같이 쓴다. 예전 정리는 대기 중인 모든 줄을 SENT로 바꿔,
시험이 도는 사이 새 나들이의 마침 사건(WalkEnded)이 처리 없이 사라져 결과가 202로 남고 후기 · 사진이 404가 됐음.
"""

import json
import uuid

import pytest
from sqlalchemy import text

from tests.integration.conftest import TEST_COUPLE_PREFIX, Couple, cleanup_test_leftovers_in, drain_test_messages

pytestmark = pytest.mark.integration


def test_cleanup_leaves_pending_events_of_foreign_outings(world):
    """실제 서비스가 막 적은 WalkEnded(시험 부부가 아닌 나들이)는 정리 뒤에도 PENDING(커밋 안 해 작업자와 안 겹침)."""
    event_id = str(uuid.uuid4())
    with world.db.connect() as conn:
        tx = conn.begin()
        conn.execute(
            text(
                "INSERT INTO outbox (event_id, event_type, schema_version, occurred_at, channel, payload, status) "
                "VALUES (:e, 'WalkEnded', 1, UTC_TIMESTAMP(3), 'INNER_EVENT', :p, 'PENDING')"
            ),
            {"e": event_id, "p": json.dumps({"outing_id": str(uuid.uuid4())})},
        )
        cleanup_test_leftovers_in(conn)
        status = conn.execute(text("SELECT status FROM outbox WHERE event_id = :e"), {"e": event_id}).scalar()
        tx.rollback()
    assert status == "PENDING"


def test_test_couples_use_test_prefix_and_valid_uuid():
    couple = Couple()
    assert couple.couple_id.startswith(TEST_COUPLE_PREFIX)
    assert str(uuid.UUID(couple.couple_id)) == couple.couple_id


class FakeSqs:
    """메시지 목록을 한 번씩 내주는 SQS 대역."""

    def __init__(self, bodies):
        self.queue = [{"Body": b, "ReceiptHandle": f"h{i}"} for i, b in enumerate(bodies)]
        self.deleted, self.released = [], []

    def receive_message(self, **_):
        taken, self.queue = self.queue[:10], self.queue[10:]
        return {"Messages": taken}

    def delete_message(self, QueueUrl, ReceiptHandle):  # noqa: N803 - boto3 이름
        self.deleted.append(ReceiptHandle)

    def change_message_visibility(self, QueueUrl, ReceiptHandle, VisibilityTimeout):  # noqa: N803
        self.released.append((ReceiptHandle, VisibilityTimeout))


def test_drain_deletes_only_test_messages_and_releases_foreign():
    real = json.dumps({"outing_id": "o1", "couple_id": "real-couple", "points": []})
    mine = json.dumps({"outing_id": "o2", "couple_id": TEST_COUPLE_PREFIX + "abcd-4000-8000-000000000000"})
    sqs = FakeSqs([real, mine])
    drain_test_messages(sqs, "url")
    assert sqs.deleted == ["h1"]
    assert sqs.released == [("h0", 0)]
