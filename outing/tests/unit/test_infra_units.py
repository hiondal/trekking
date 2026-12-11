"""외부 연결 없는 어댑터 시험: 차단기 · 서비스 토큰 · 토큰 검증 · 바깥 호출 · 푸시."""

import json
from datetime import UTC, datetime

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app.application.models.common import DependencyUnavailableError, OutingError
from app.domain.walk.entities import PushMessage
from app.domain.walk.enums import NotificationType
from app.infrastructure.circuit_breaker import CircuitBreaker
from app.infrastructure.http_clients import HttpCourseClient, HttpMemberClient
from app.infrastructure.jwt_token_verifier import JwtTokenVerifier
from app.infrastructure.push_gateways import FcmPushGateway, WebFeedPushGateway
from app.infrastructure.service_token import ServiceTokenIssuer


def ec_pair():
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private, public


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_circuit_opens_after_threshold_and_half_opens_after_reset():
    clock = Clock()
    breaker = CircuitBreaker(3, 30, clock)
    for _ in range(2):
        breaker.record_failure()
    assert breaker.allow() and not breaker.is_open
    breaker.record_failure()
    assert breaker.is_open and not breaker.allow()
    clock.t += 31
    assert breaker.allow()  # 반열림: 한 번 허용
    assert not breaker.allow()  # 그 사이엔 다시 막음
    breaker.record_success()
    assert not breaker.is_open and breaker.allow()


def test_service_token_claims_and_missing_key():
    private, public = ec_pair()
    token = ServiceTokenIssuer(private, "outing-service", 60, algorithm="ES256").issue("member")
    claims = jwt.decode(token, public, algorithms=["ES256"], audience="member", options={"verify_exp": False})
    assert claims["sub"] == "outing-service" and claims["aud"] == "member" and claims["exp"] - claims["iat"] == 60
    with pytest.raises(DependencyUnavailableError):
        ServiceTokenIssuer("", "outing", 60).issue("member")


def test_service_token_default_algorithm_is_rs256():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    token = ServiceTokenIssuer(private, "outing-service", 60).issue("course")
    claims = jwt.decode(token, public, algorithms=["RS256"], audience="course", options={"verify_exp": False})
    assert claims["sub"] == "outing-service" and claims["iss"] == "outing-service"


def make_token(private, **claims):
    now = int(datetime.now(UTC).timestamp())
    return jwt.encode({"iss": "member", "exp": now + 600, **claims}, private, algorithm="ES256")


def test_verifier_accepts_each_kind_and_rejects_cross_use():
    private, public = ec_pair()
    verifier = JwtTokenVerifier(public, "member", "outing")
    parent = verifier.verify_parent(make_token(private, sub="p1", couple_id="c1", device_id="d1"))
    assert (parent.person_id, parent.couple_id, parent.device_id) == ("p1", "c1", "d1")
    child = verifier.verify_child_link(make_token(private, sub="k1", couple_id="c1", accepted_parent_ids=["p1", "p2"]))
    assert child.accepted_parent_ids == ("p1", "p2")
    admin = verifier.verify_admin(make_token(private, sub="op", roles=["RIGHTS_HANDLER"]))
    assert admin.roles == ("RIGHTS_HANDLER",)
    with pytest.raises(OutingError):  # 자녀 열쇠로 부모님 API 불가
        verifier.verify_parent(make_token(private, sub="k1", couple_id="c1", accepted_parent_ids=[]))
    with pytest.raises(OutingError):
        verifier.verify_child_link(make_token(private, sub="p1", couple_id="c1"))


def test_verifier_accepts_child_link_claims_exactly_as_member_service_issues_them():
    """회원 서비스 발급기(issue_child_link_key)가 싣는 클레임 그대로 통과, 부부 번호가 없으면 401."""
    private, public = ec_pair()
    verifier = JwtTokenVerifier(public, "member-service", "outing")
    member_claims = {
        "iss": "member-service",
        "sub": "child-1",
        "typ": "child_link",
        "jti": "j1",
        "iat": 1,
        "key_id": "k1",
        "scope": ["signup", "connection"],
        "accepted_parent_ids": ["p1"],
        "couple_id": "couple-1",
    }
    child = verifier.verify_child_link(make_token(private, **member_claims))
    assert (child.child_id, child.couple_id, child.accepted_parent_ids) == ("child-1", "couple-1", ("p1",))
    without_couple = {k: v for k, v in member_claims.items() if k != "couple_id"}
    with pytest.raises(OutingError) as error:  # 계약(yaml childLinkKey)의 필수 클레임
        verifier.verify_child_link(make_token(private, **without_couple))
    assert error.value.status_code == 401


def test_verifier_rejects_bad_signature_expired_issuer_audience_and_empty_key():
    private, public = ec_pair()
    other_private, _ = ec_pair()
    verifier = JwtTokenVerifier(public, "member", "outing")
    cases = [
        make_token(other_private, sub="p", couple_id="c"),
        jwt.encode({"iss": "member", "sub": "p", "couple_id": "c", "exp": 1}, private, algorithm="ES256"),
        jwt.encode({"iss": "evil", "sub": "p", "couple_id": "c", "exp": 9_999_999_999}, private, algorithm="ES256"),
        make_token(private, sub="p", couple_id="c", aud="course"),
        "not-a-token",
    ]
    for token in cases:
        with pytest.raises(OutingError) as err:
            verifier.verify_parent(token)
        assert err.value.status_code == 401
    with pytest.raises(OutingError):
        JwtTokenVerifier("", "member", "outing").verify_parent(make_token(private, sub="p", couple_id="c"))
    assert verifier.verify_parent(make_token(private, sub="p", couple_id="c", aud=["outing"])).person_id == "p"


def signer():
    private, _ = ec_pair()
    return ServiceTokenIssuer(private, "outing-service", 60, algorithm="ES256")


def client_with(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_course_client_parses_response_and_sends_service_token():
    seen = {}

    def handler(request):
        seen["auth"], seen["url"] = request.headers["Authorization"], str(request.url)
        return httpx.Response(
            200,
            json={
                "departure_allowed": False,
                "block_reason": "CONTROLLED",
                "current_bundle_version": 7,
                "has_severe_warning": True,
                "course_name": "북한산",
            },
        )

    status = HttpCourseClient("http://course", signer(), CircuitBreaker(3, 30), client_with(handler)).check_departure(
        "c1", 3
    )
    assert (status.allowed, status.block_reason, status.current_bundle_version, status.weather_warning) == (
        False,
        "CONTROLLED",
        7,
        True,
    )
    assert seen["auth"].startswith("Bearer ") and "bundle_version=3" in seen["url"]
    assert "/internal/courses/c1/departure-check" in seen["url"]


def test_course_client_404_means_not_allowed_and_failures_open_circuit():
    breaker = CircuitBreaker(2, 30)
    not_found = HttpCourseClient("http://c", signer(), breaker, client_with(lambda r: httpx.Response(404)))
    assert not_found.check_departure("c1", 1).allowed is False
    broken = HttpCourseClient("http://c", signer(), breaker, client_with(lambda r: httpx.Response(500)))
    for _ in range(2):
        with pytest.raises(DependencyUnavailableError):
            broken.check_departure("c1", 1)
    calls = []
    guarded = HttpCourseClient(
        "http://c", signer(), breaker, client_with(lambda r: calls.append(1) or httpx.Response(200))
    )
    with pytest.raises(DependencyUnavailableError):
        guarded.check_departure("c1", 1)
    assert calls == []  # 차단기가 열려 호출하지 않음


def test_clients_turn_timeouts_bad_json_and_shape_errors_into_unavailable():
    def timeout(request):
        raise httpx.ConnectTimeout("slow")

    for handler in (
        timeout,
        lambda r: httpx.Response(200, text="<html>"),
        lambda r: httpx.Response(200, json={"x": 1}),
    ):
        client = HttpCourseClient("http://c", signer(), CircuitBreaker(99, 30), client_with(handler))
        with pytest.raises(DependencyUnavailableError):
            client.check_departure("c1", 1)
        member = HttpMemberClient("http://m", signer(), CircuitBreaker(99, 30), client_with(handler))
        with pytest.raises(DependencyUnavailableError):
            member.get_notification_profile("couple")


def test_member_client_maps_devices_and_child_visibility():
    body = {
        "pseudonym_id": "ps_1",
        "members": [
            {
                "person_id": "a",
                "devices": [{"device_id": "d", "platform": "ANDROID", "push_token": "t1"}],
                "child_visibility": [{"child_id": "k", "enabled_items": ["CHEER_RECEIVE"]}],
            },
            {"person_id": "b", "devices": [], "child_visibility": []},
        ],
    }
    profile = HttpMemberClient(
        "http://m", signer(), CircuitBreaker(3, 30), client_with(lambda r: httpx.Response(200, json=body))
    ).get_notification_profile("c")
    assert profile.pseudonym_id == "ps_1" and profile.person_ids == ["a", "b"]
    assert profile.device_tokens == {"a": ["t1"], "b": []}
    assert profile.child_share_settings["a"] == {"k": ["CHEER_RECEIVE"]}


def message(silent=False, tokens=("fcm:tok1",)):
    return PushMessage("n1", "o1", "p1", NotificationType.REST_SIGNAL, "쉬어 가요", tokens, silent, {"k": 3})


def fcm_account(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    path = tmp_path / "sa.json"
    path.write_text(
        json.dumps(
            {
                "client_email": "sa@x.iam",
                "private_key": pem,
                "project_id": "proj",
                "token_uri": "https://oauth.test/token",
            }
        )
    )
    return str(path)


def test_fcm_gateway_exchanges_token_once_and_sends_v1_body(tmp_path):
    sent, token_calls = [], []

    def handler(request):
        if str(request.url) == "https://oauth.test/token":
            token_calls.append(1)
            return httpx.Response(200, json={"access_token": "AT", "expires_in": 3600})
        sent.append((str(request.url), request.headers["Authorization"], json.loads(request.content)))
        return httpx.Response(200, json={"name": "m"})

    gateway = FcmPushGateway(fcm_account(tmp_path), "https://fcm.test", client_with(handler), CircuitBreaker(3, 30))
    gateway.send(message())
    gateway.send(message(silent=True))
    assert len(token_calls) == 1  # 접근 토큰 재사용
    url, auth, body = sent[0]
    assert url == "https://fcm.test/v1/projects/proj/messages:send" and auth == "Bearer AT"
    assert body["message"]["token"] == "tok1" and body["message"]["notification"]["body"] == "쉬어 가요"
    assert body["message"]["android"]["priority"] == "HIGH" and body["message"]["data"]["k"] == "3"
    assert "notification" not in sent[1][2]["message"]  # 조용한 알림은 data만


def test_fcm_gateway_failure_paths(tmp_path):
    ok_token = lambda r: httpx.Response(200, json={"access_token": "AT", "expires_in": 3600})  # noqa: E731

    def failing(request):
        return ok_token(request) if "oauth" in str(request.url) else httpx.Response(404, json={})

    gateway = FcmPushGateway(fcm_account(tmp_path), "https://fcm.test", client_with(failing), CircuitBreaker(2, 30))
    for _ in range(2):
        with pytest.raises(DependencyUnavailableError):
            gateway.send(message())
    with pytest.raises(DependencyUnavailableError, match="circuit"):
        gateway.send(message())
    with pytest.raises(DependencyUnavailableError):
        gateway.send(message(tokens=()))
    missing = FcmPushGateway("/nonexistent.json", "https://fcm.test", client_with(failing), CircuitBreaker(5, 30))
    with pytest.raises(DependencyUnavailableError):
        missing.send(message())


def test_fcm_partial_success_counts_as_sent(tmp_path):
    def handler(request):
        if "oauth" in str(request.url):
            return httpx.Response(200, json={"access_token": "AT", "expires_in": 3600})
        return httpx.Response(200 if json.loads(request.content)["message"]["token"] == "good" else 404, json={})

    gateway = FcmPushGateway(fcm_account(tmp_path), "https://fcm.test", client_with(handler), CircuitBreaker(3, 30))
    gateway.send(message(tokens=("bad", "good")))


def test_web_feed_gateway_accepts_without_calling_anything():
    WebFeedPushGateway().send(message())


def test_member_client_key_status_caches_active_only_and_fails_closed():
    calls = []
    answers = iter(
        [
            httpx.Response(200, json={"active": True}),
            httpx.Response(200, json={"active": False}),
            httpx.Response(404, json={}),
            httpx.Response(503),
        ]
    )
    now = [0.0]

    def handler(request):
        calls.append(str(request.url))
        return next(answers)

    member = HttpMemberClient("http://m", signer(), CircuitBreaker(99, 30), client_with(handler), lambda: now[0])
    assert member.is_active("k1", "c1") and member.is_active("k1", "c1") and len(calls) == 1  # 15초 안 재사용
    assert "/internal/child-link-keys/k1" in calls[0] and "child_id=c1" in calls[0]
    now[0] = 16.0
    assert member.is_active("k1", "c1") is False  # 폐기 답은 보관하지 않음
    assert member.is_active("k2", "c1") is False  # 없는 열쇠(404)
    assert member.is_active("", "c1") is False and len(calls) == 3
    with pytest.raises(DependencyUnavailableError):
        member.is_active("k3", "c1")
