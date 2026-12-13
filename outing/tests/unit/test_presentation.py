"""표현 계층 시험: 서비스를 대역으로 바꿔 경로 · 인증 · 오류 변환 · 성공 코드를 확인."""

from datetime import UTC, datetime
from sqlite3 import PARSE_DECLTYPES, converters
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.application.models import ApiConfig
from app.application.models.cheerpoint import CheerSendResponse
from app.application.models.common import (
    AdminClaims,
    ChildLinkClaims,
    DependencyUnavailableError,
    OutingError,
    ParentClaims,
    unauthorized,
)
from app.application.models.walk import HealthResponse, ReadinessResponse, RestSignalResponse
from app.application.services.cheerpoint_services import CheerQueryService
from app.bootstrap import load_api_config
from app.infrastructure.cheerpoint.mariadb_point_ledger import MariaDbPointLedger
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork
from app.presentation.api import create_app

NOW = datetime(2026, 12, 12, tzinfo=UTC)
OUTING = "3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f10"


class Calls(list):
    """호출 기록."""


def build(**services):
    """필요한 서비스 대역만 담은 묶음."""
    calls = Calls()
    auth = SimpleNamespace(
        parent=lambda token: (
            ParentClaims("p1", "c1", "d1") if token == "good" else (_ for _ in ()).throw(unauthorized())
        ),
        child_link=lambda token: ChildLinkClaims("k1", "c1", ("p1",)),
        admin=lambda token: AdminClaims("op1", ("RIGHTS_HANDLER",)),
    )
    container = SimpleNamespace(auth=auth, **services)
    return TestClient(create_app(container, ApiConfig()), raise_server_exceptions=False), calls


BEARER = {"Authorization": "Bearer good"}


def test_health_and_ready_are_public_and_ready_returns_503_when_not_ready():
    health = SimpleNamespace(
        health=lambda: HealthResponse(service="outing", version="1", checked_at=NOW),
        readiness=lambda: ReadinessResponse(status="NOT_READY", checks={"database": "DOWN"}, checked_at=NOW),
    )
    client, _ = build(health=health)
    assert client.get("/health").json()["status"] == "UP"
    ready = client.get("/ready")
    assert ready.status_code == 503 and ready.json()["status"] == "NOT_READY"


def test_missing_or_bad_token_is_401_error_response_with_trace_id():
    client, _ = build()
    res = client.get("/outings/invitations")
    assert res.status_code == 401 and res.json()["code"] == "UNAUTHORIZED"
    assert res.json()["trace_id"] == res.headers["X-Request-Id"]
    assert client.get("/outings/invitations", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert client.get("/outings/invitations", headers={"Authorization": "Basic good"}).status_code == 401


def test_request_id_header_is_echoed():
    client, _ = build()
    res = client.get("/outings/invitations", headers={"X-Request-Id": "abc-123"})
    assert res.headers["X-Request-Id"] == "abc-123" and res.json()["trace_id"] == "abc-123"


def test_invitations_route_is_not_swallowed_by_outing_id_route():
    seen = []
    walk = SimpleNamespace(
        invitations=lambda claims: seen.append(claims.person_id) or {"invitations": []},
        status=lambda claims, outing_id: pytest.fail("status route must not match /invitations"),
    )
    client, _ = build(walk_start=walk)
    assert client.get("/outings/invitations", headers=BEARER).json() == {"invitations": []}
    assert seen == ["p1"]


def test_multi_status_endpoints_use_service_chosen_code():
    signal = SimpleNamespace(
        send=lambda claims, outing_id, req: (
            200,
            RestSignalResponse(signal_id=str(req.signal_id), result="BUNDLED", message="m"),
        )
    )
    client, _ = build(rest_signal=signal)
    res = client.post(
        f"/outings/{OUTING}/rest-signals",
        json={"signal_id": "6b1d5d1e-3f0c-4a53-8b8e-1d7b6e9a8c21", "pressed_at": NOW.isoformat()},
        headers=BEARER,
    )
    assert res.status_code == 200 and res.json()["result"] == "BUNDLED"


def test_result_202_carries_retry_after_header():
    from app.application.models.record import RecordPendingResponse

    record = SimpleNamespace(
        result=lambda claims, outing_id: (202, RecordPendingResponse(retry_after_seconds=4, message="m"))
    )
    client, _ = build(record_query=record)
    res = client.get(f"/outings/{OUTING}/result", headers=BEARER)
    assert res.status_code == 202 and res.headers["Retry-After"] == "4"


def test_validation_errors_become_400_invalid_request_with_details():
    client, _ = build()
    res = client.post(f"/outings/{OUTING}/rest-signals", json={"signal_id": "nope"}, headers=BEARER)
    assert res.status_code == 400
    body = res.json()
    assert body["code"] == "INVALID_REQUEST" and body["details"] and body["trace_id"]


def test_business_and_dependency_errors_are_mapped():
    def not_found(*a):
        raise OutingError("OUTING_NOT_FOUND", "없어요", 404)

    def down(*a):
        raise DependencyUnavailableError("db")

    def boom(*a):
        raise RuntimeError("secret internals")

    client, _ = build(
        walk_start=SimpleNamespace(status=not_found), memory_query=SimpleNamespace(detail=down, summary=boom)
    )
    assert client.get(f"/outings/{OUTING}", headers=BEARER).json()["code"] == "OUTING_NOT_FOUND"
    assert client.get(f"/memories/{OUTING}", headers=BEARER).status_code == 503
    crashed = client.get("/memories", headers=BEARER)
    assert crashed.status_code == 500 and "secret" not in crashed.text and crashed.json()["code"] == "INTERNAL_ERROR"
    assert client.get("/nope").json()["code"] == "NOT_FOUND"


def test_query_parameter_ranges_are_enforced():
    client, _ = build(
        cheer_query=SimpleNamespace(
            history=lambda c, page, size, outing_id: {"page": page, "size": size, "has_next": False, "items": []}
        )
    )
    assert client.get("/points/history?size=51", headers=BEARER).status_code == 400
    assert client.get("/points/history?page=-1", headers=BEARER).status_code == 400
    assert client.get("/points/history?outing_id=bad-id", headers=BEARER).status_code == 400
    assert client.get("/points/history?page=2&size=10", headers=BEARER).json()["page"] == 2


def test_point_history_filters_before_paging_and_preserves_couple_scope(tmp_path, monkeypatch):
    """브라우저 공용 DB와 분리된 시험 표에서 실제 조회 SQL을 확인함."""
    other_outing = "3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f11"
    other_couple = "3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f12"
    unknown = "3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f13"
    monkeypatch.setitem(converters, "POINT_TIMESTAMP", lambda value: datetime.fromisoformat(value.decode()))
    engine = create_engine(f"sqlite:///{tmp_path / 'points.db'}", connect_args={"detect_types": PARSE_DECLTYPES})
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE point_entry (entry_id TEXT, couple_id TEXT, outing_id TEXT, reason TEXT,
                unique_key TEXT, points INTEGER, capped INTEGER, earned_at POINT_TIMESTAMP)
        """))
        conn.execute(
            text("INSERT INTO point_entry VALUES (:i, :c, :o, :r, :i, :p, 0, :t)"),
            [
                {"i": "1", "c": "c1", "o": OUTING, "r": "WALK_REVIEW", "p": 5, "t": "2026-12-12 00:00:00"},
                {"i": "2", "c": "c1", "o": OUTING, "r": "PHOTO", "p": 5, "t": "2026-12-12 01:00:00"},
                {"i": "3", "c": "c1", "o": other_outing, "r": "CHILD_CHEER", "p": 10, "t": "2026-12-13 00:00:00"},
                {"i": "4", "c": "c2", "o": other_couple, "r": "PHOTO", "p": 5, "t": "2026-12-14 00:00:00"},
            ],
        )
    ledger = MariaDbPointLedger(MariaDbUnitOfWork(engine))
    query = CheerQueryService(outings=Mock(), cheers=Mock(), points=ledger, config=Mock())
    client, _ = build(cheer_query=query)
    assert client.get("/points/history", params={"outing_id": OUTING}).status_code == 401
    response = client.get("/points/history?size=1", headers=BEARER)
    assert response.status_code == 200 and response.json()["has_next"]
    assert [item["reason"] for item in response.json()["items"]] == ["CHILD_CHEER"]
    scoped = client.get("/points/history", params={"outing_id": OUTING}, headers=BEARER)
    assert scoped.status_code == 200 and scoped.json()["has_next"] is False
    assert [(item["reason"], item["points"]) for item in scoped.json()["items"]] == [("PHOTO", 5), ("WALK_REVIEW", 5)]
    second = client.get("/points/history", params={"outing_id": OUTING, "page": 1, "size": 1}, headers=BEARER)
    assert second.status_code == 200 and second.json()["items"] == scoped.json()["items"][1:]
    for outing_id in (other_couple, unknown):
        empty = client.get("/points/history", params={"outing_id": outing_id}, headers=BEARER)
        assert empty.status_code == 200 and empty.json()["items"] == [] and empty.json()["has_next"] is False


def test_child_link_and_admin_routes_use_their_own_claims():
    got = {}
    cheer = SimpleNamespace(
        send=lambda claims, req: (
            got.update(child=claims.child_id) or (201, CheerSendResponse(cheer_id="c", message="m"))
        )
    )
    admin = SimpleNamespace(
        process=lambda claims, req: (
            got.update(op=claims.operator_id)
            or {
                "request_type": req.request_type,
                "rights_request_id": req.rights_request_id,
                "processed_count": 1,
                "processed_at": NOW,
            }
        )
    )
    client, _ = build(cheer_send=cheer, admin_location=admin)
    sent = client.post(
        "/child-link/cheers",
        json={
            "request_id": "6b1d5d1e-3f0c-4a53-8b8e-1d7b6e9a8c21",
            "recipient_parent_id": "p1",
            "preset_phrase_id": "P1",
            "sender_title": "첫째",
        },
        headers=BEARER,
    )
    assert sent.status_code == 201
    done = client.post(
        "/admin/location-requests",
        json={"request_type": "BULK_DELETE_EXPIRED", "rights_request_id": "r"},
        headers=BEARER,
    )
    assert done.status_code == 200 and got == {"child": "k1", "op": "op1"}


def test_gateway_claims_mode_reads_claim_headers_not_tokens():
    seen = []
    walk = SimpleNamespace(invitations=lambda claims: seen.append(claims) or {"invitations": []})
    container = SimpleNamespace(walk_start=walk, auth=None)
    client = TestClient(create_app(container, ApiConfig(auth_mode="gateway_claims")), raise_server_exceptions=False)
    assert client.get("/outings/invitations").status_code == 401
    ok = client.get("/outings/invitations", headers={"X-Auth-Person-Id": "p9", "X-Auth-Couple-Id": "c9"})
    assert ok.status_code == 200 and seen[0].person_id == "p9" and seen[0].couple_id == "c9"


def test_cors_origins_are_split_from_environment(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://a.test, http://b.test ,")
    assert load_api_config().cors_allowed_origins == ["http://a.test", "http://b.test"]


def test_request_models_are_strict_about_booleans_and_photo_size():
    import pytest
    from pydantic import ValidationError

    from app.application.models.record import PhotoUploadKeyRequest
    from app.application.models.walk import OutingReadyRequest

    with pytest.raises(ValidationError):
        OutingReadyRequest(location_consent_version="v1", permissions_granted="yes")
    assert OutingReadyRequest(location_consent_version="v1", permissions_granted=True).permissions_granted is True
    assert PhotoUploadKeyRequest(photo_id="p", file_size_bytes=1_048_576).file_size_bytes == 1_048_576
    with pytest.raises(ValidationError):
        PhotoUploadKeyRequest(photo_id="p", file_size_bytes=1_048_577)
