"""표현 계층 시험: 인증 · 권한 · 오류 본문 · 요청 번호. 서비스는 호출만 확인하는 시험용 대체."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.application.models import ApiConfig
from app.application.models.api import DepartureCheckResponse
from app.application.models.common import CourseError, DependencyUnavailableError
from app.application.models.records import ServiceClaims
from app.presentation.api import create_app

COURSE_ID = "11111111-1111-1111-1111-111111111111"


class Tokens:
    """토큰 문자열을 클레임으로 바꾸는 시험용 검증기(서명 검증은 어댑터 시험에서 확인함)."""

    def verify_human(self, token):
        table = {
            "parent": {"sub": "p1", "typ": "parent", "couple_id": "c1", "device_id": "d1"},
            "operator": {"sub": "op1", "typ": "operator", "roles": ["COURSE_MANAGER"]},
            "viewer": {"sub": "op2", "typ": "operator", "roles": ["VIEWER"]},
            "child": {"sub": "k1", "typ": "child_link", "couple_id": "c1", "accepted_parent_ids": ["p1"]},
            "setup": {"sub": "p1", "typ": "setup", "couple_id": "c1"},
            "operator_as_parent": {"sub": "op1", "typ": "operator", "couple_id": "c1"},
            "untyped": {"sub": "p1", "couple_id": "c1"},
        }
        if token not in table:
            raise CourseError("UNAUTHORIZED", "다시 로그인해 주세요", 401)
        return table[token]

    def verify_service(self, token):
        if token == "outing":
            return ServiceClaims("outing-service")
        if token == "other":
            return ServiceClaims("billing")
        raise CourseError(
            "FORBIDDEN" if token in ("parent", "operator") else "UNAUTHORIZED",
            "x",
            403 if token in ("parent", "operator") else 401,
        )


class Departure:
    def check(self, course_id, version):
        return DepartureCheckResponse(
            course_id=course_id,
            course_name="북한산 둘레길",
            distinguishing_name=None,
            departure_allowed=True,
            block_reason=None,
            control_status="NOT_CONTROLLED",
            source_check_times=[],
            current_bundle_version=version,
            redownload_recommended=False,
            has_severe_warning=False,
            warning_types=[],
            weather_status="VALID",
            weather_base_time=None,
            has_overdue_shelter=False,
        )


def services(**extra):
    base = {
        "tokens": Tokens(),
        "departure": Departure(),
        "interests": SimpleNamespace(
            record=lambda claims, code: (_ for _ in ()).throw(DependencyUnavailableError("db-internal-detail"))
        ),
        "ops": SimpleNamespace(
            readiness=lambda: SimpleNamespace(status="NOT_READY", model_dump=lambda mode: {"status": "NOT_READY"})
        ),
    }
    base.update(extra)
    return SimpleNamespace(**base)


@pytest.fixture
def client():
    return TestClient(create_app(services(), ApiConfig()), raise_server_exceptions=False)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_parent_route_requires_token(client):
    response = client.get(f"/courses/{COURSE_ID}")
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "UNAUTHORIZED" and body["trace_id"] == response.headers["X-Request-Id"]


def test_operator_role_is_enforced(client):
    assert client.get("/admin/control-status", headers=auth("viewer")).status_code == 403
    assert client.get("/admin/control-status", headers=auth("parent")).status_code == 403  # 부모님 토큰은 역할 없음


def test_internal_route_accepts_only_outing_service_token(client):
    url = f"/internal/courses/{COURSE_ID}/departure-check?bundle_version=2"
    assert client.get(url, headers=auth("outing")).json()["current_bundle_version"] == 2
    assert client.get(url, headers=auth("parent")).status_code == 403  # 사람 토큰 거부
    assert client.get(url, headers=auth("other")).status_code == 403  # 다른 서비스 거부
    assert client.get(url).status_code == 401
    assert client.get(f"/internal/courses/{COURSE_ID}/departure-check", headers=auth("outing")).status_code == 400


def test_invalid_path_and_body_give_400_error_response(client):
    assert client.get("/courses/not-a-uuid", headers=auth("parent")).status_code == 400
    response = client.post("/courses/interests", headers=auth("parent"), json={})
    assert response.status_code == 400 and response.json()["code"] == "INVALID_REQUEST"


def test_dependency_failure_is_503_without_internal_detail(client):
    response = client.post("/courses/interests", headers=auth("parent"), json={"feature_code": "COUPLE_PASS"})
    assert response.status_code == 503 and "db-internal-detail" not in response.text


def test_ready_returns_503_when_not_ready(client):
    assert client.get("/ready").status_code == 503


def test_gateway_claims_mode_reads_headers():
    app = create_app(services(), ApiConfig(auth_mode="gateway_claims"))
    http = TestClient(app, raise_server_exceptions=False)
    assert http.get(f"/courses/{COURSE_ID}").status_code == 401
    assert (
        http.get("/admin/control-status", headers={"X-Claim-Person-Id": "op", "X-Claim-Role": "VIEWER"}).status_code
        == 403
    )


def test_bundle_routes_only_when_enabled():
    off = TestClient(create_app(services(), ApiConfig()), raise_server_exceptions=False)
    assert off.get("/bundles/manifest.json").status_code == 404
    bundles = SimpleNamespace(read=lambda path: b'{"v":1}' if path.endswith("manifest.json") else None)
    on = TestClient(create_app(services(bundles=bundles), ApiConfig(bundle_static_enabled=True)))
    ok = on.get("/bundles/manifest.json")
    assert ok.status_code == 200 and ok.json() == {"v": 1} and ok.headers["Cache-Control"] == "no-cache"
    assert on.get("/bundles/config/9.json").status_code == 404


@pytest.mark.parametrize("who", ["child", "setup", "operator_as_parent", "untyped"])
def test_parent_endpoints_reject_non_parent_tokens(client, who):
    """자녀 링크 열쇠 · 연결 단계 · 운영자 · 종류 없는 토큰은 부모님 창구 6곳에서 모두 401."""
    headers = auth(who)
    assert client.get("/courses/recommendations", headers=headers).status_code == 401
    assert client.get("/courses/saved", headers=headers).status_code == 401
    assert client.get(f"/courses/{COURSE_ID}", headers=headers).status_code == 401
    assert client.put(f"/courses/{COURSE_ID}/saved", headers=headers, json={"saved": True}).status_code == 401
    assert client.post("/courses/interests", headers=headers, json={"feature_code": "COUPLE_PASS"}).status_code == 401
    shelter = "22222222-2222-2222-2222-222222222222"
    report = client.post(f"/courses/{COURSE_ID}/shelters/{shelter}/reports", headers=headers, json={})
    assert report.status_code == 401


def test_admin_endpoints_reject_child_link_key(client):
    assert client.get("/admin/control-status", headers=auth("child")).status_code == 401
