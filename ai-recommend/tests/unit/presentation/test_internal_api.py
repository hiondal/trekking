"""내부 창구(/internal/*) · /ready · 오류 응답 · X-Request-Id(가짜 서비스 주입)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.application.models import AiRecommendError
from app.application.services.event_intake_service import EventIntakeService
from app.application.services.ops_status_service import OpsStatusService
from app.domain.entities import CoupleInput
from app.presentation.api import create_app
from tests.fakes import (
    FakeConfig,
    FakeLlm,
    FakeOutbox,
    FakeProcessed,
    FakeQueue,
    FakeRecommendRepo,
    FakeSentenceRepo,
    FakeUow,
    FakeUsage,
    FakeVerifier,
    FixedClock,
)

BODY = {"target_type": "REGION", "region": "SEOUL-NORTH", "reason": "WEIGHT_CHANGED", "requested_by": "ops-tool"}


def build(queue_up=True):
    repo = FakeRecommendRepo()
    repo.save_couple_input(CoupleInput("ps_1", 1, "60s", "SEOUL-NORTH", 1, 1))
    repo.replace_candidates("SEOUL-NORTH", [], 1)
    queue = FakeQueue(up=queue_up, fail=not queue_up)
    intake = EventIntakeService(FakeProcessed(), repo, FakeSentenceRepo(), queue, FakeOutbox(), FakeUow(), FixedClock())
    ops = OpsStatusService(repo, FakeSentenceRepo(), queue, FakeUsage(), FakeLlm(), FakeConfig(), FixedClock())
    services = SimpleNamespace(intake=intake, ops=ops, token_verifier=FakeVerifier())
    return TestClient(create_app(service=services), raise_server_exceptions=False), queue


def test_recompute_202_and_request_id_echo():
    client, queue = build()
    res = client.post("/internal/recompute", json=BODY,
                      headers={"Authorization": "Bearer ok-ai.recompute", "X-Request-Id": "req_abc-1"})
    assert res.status_code == 202 and res.headers["X-Request-Id"] == "req_abc-1"
    body = res.json()
    assert (body["request_id"], body["target_type"]) == ("req_abc-1", "REGION")
    assert (body["target_couple_count"], body["accepted_job_count"]) == (1, 1) and body["accepted_at"]
    assert len(queue.jobs) == 1


def test_missing_token_is_401_even_with_bad_body():
    client, _ = build()
    res = client.post("/internal/recompute", json={"target_type": "NOPE"})
    assert res.status_code == 401 and res.json()["code"] == "UNAUTHORIZED"
    assert res.json()["trace_id"] == res.headers["X-Request-Id"] and res.headers["X-Request-Id"].startswith("req_")


def test_wrong_scope_403():
    client, _ = build()
    res = client.get("/internal/metrics", headers={"Authorization": "Bearer ok-ai.recompute"})
    assert res.status_code == 403 and res.json()["code"] == "FORBIDDEN"


@pytest.mark.parametrize("body", [
    {**BODY, "region": None},
    {**BODY, "target_type": "PLANET"},
    {"target_type": "COUPLE", "reason": "DATA_FIX", "requested_by": "ops-tool"},
    {**BODY, "reason": "x" * 500},
])
def test_invalid_body_400_with_fields_only(body):
    client, _ = build()
    res = client.post("/internal/recompute", json=body, headers={"Authorization": "Bearer ok-ai.recompute"})
    assert res.status_code == 400 and res.json()["code"] == "INVALID_RECOMPUTE_TARGET"
    assert set(res.json()) == {"code", "message", "details", "trace_id"}


def test_bad_request_id_is_replaced():
    client, _ = build()
    res = client.get("/health", headers={"X-Request-Id": "bad id with spaces"})
    assert res.headers["X-Request-Id"].startswith("req_")


def test_queue_down_on_recompute_is_503():
    client, _ = build(queue_up=False)
    res = client.post("/internal/recompute", json=BODY, headers={"Authorization": "Bearer ok-ai.recompute"})
    assert res.status_code == 503 and res.json()["code"] == "QUEUE_UNAVAILABLE"


def test_metrics_and_ready():
    client, _ = build()
    res = client.get("/internal/metrics", headers={"Authorization": "Bearer ok-ai.metrics.read"})
    assert res.status_code == 200
    assert set(res.json()) >= {"llm_usage", "circuit_breaker", "sentence_stats", "recompute_queue", "generated_at"}
    assert client.get("/ready").status_code == 200
    down, _ = build(queue_up=False)
    ready = down.get("/ready")
    assert ready.status_code == 503 and ready.json()["status"] == "NOT_READY"


def test_unexpected_error_is_500_without_internal_detail():
    client, _ = build()

    class Boom:
        def collect_metrics(self):
            raise RuntimeError("db password=secret")

    services = SimpleNamespace(intake=None, ops=Boom(), token_verifier=FakeVerifier())
    client = TestClient(create_app(service=services), raise_server_exceptions=False)
    res = client.get("/internal/metrics", headers={"Authorization": "Bearer ok-ai.metrics.read"})
    assert res.status_code == 500 and res.json()["code"] == "INTERNAL_ERROR" and "secret" not in res.text


def test_ai_error_mapping_keeps_status():
    class Unavailable:
        def collect_metrics(self):
            raise AiRecommendError("SERVICE_UNAVAILABLE", "DB 연결 실패", 503)

    services = SimpleNamespace(intake=None, ops=Unavailable(), token_verifier=FakeVerifier())
    client = TestClient(create_app(service=services), raise_server_exceptions=False)
    res = client.get("/internal/metrics", headers={"Authorization": "Bearer ok-ai.metrics.read"})
    assert res.status_code == 503 and res.json()["code"] == "SERVICE_UNAVAILABLE"
