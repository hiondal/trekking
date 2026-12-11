"""JWT 발급 · 검증 시험: 종류 구분, 만료, 서비스 토큰, 갱신 토큰, Gateway 클레임."""
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app.application.models.common import MemberError
from app.domain.enums import TokenKind
from app.infrastructure.jwt_token_issuer import JwtTokenIssuer
from app.infrastructure.jwt_token_verifier import GatewayClaimsVerifier, JwtTokenVerifier

EC = ec.generate_private_key(ec.SECP256R1())
RSA = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _pem(key, public=False):
    if public:
        return key.public_key().public_bytes(serialization.Encoding.PEM,
                                             serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()


class Clock:
    """움직일 수 있는 시계."""

    def __init__(self):
        self.value = datetime.now(UTC)

    def now(self):
        """현재."""
        return self.value


CLOCK = Clock()
ISSUER = JwtTokenIssuer(_pem(EC), _pem(EC, True), "kid1", "member-service", CLOCK.now)
VERIFIER = JwtTokenVerifier(_pem(EC, True), "member-service", _pem(RSA, True), "member", ["course-service"])


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_parent_access_token_round_trip():
    """부모님 접근 토큰은 기기 · 부부 번호를 싣고 검증됨."""
    pair = ISSUER.issue_parent_tokens("p1", "c1", "d1", 900, 30)
    claims = VERIFIER.verify(_headers(pair.access.token), {TokenKind.PARENT})
    assert (claims.subject, claims.couple_id, claims.device_id) == ("p1", "c1", "d1")


def test_wrong_kind_is_rejected():
    """연결 단계 토큰으로 부모님 창구를 부르면 401."""
    token = ISSUER.issue_setup_token("p1", "c1", "d1", 600).token
    with pytest.raises(MemberError) as error:
        VERIFIER.verify(_headers(token), {TokenKind.PARENT})
    assert error.value.status_code == 401


def test_refresh_token_cannot_open_api_but_can_be_read():
    """갱신 토큰은 API 토큰으로 안 통하고 갱신 해석에서만 읽힘."""
    pair = ISSUER.issue_parent_tokens("p1", "c1", "d1", 900, 30)
    with pytest.raises(MemberError):
        VERIFIER.verify(_headers(pair.refresh_token), {TokenKind.PARENT})
    assert ISSUER.read_refresh_token(pair.refresh_token).device_id == "d1"
    assert ISSUER.read_refresh_token(pair.access.token) is None
    assert ISSUER.read_refresh_token("garbage") is None


def test_expired_child_link_reports_link_expired():
    """만료된 자녀 링크 열쇠는 LINK_EXPIRED 401."""
    CLOCK.value -= timedelta(hours=1)  # 한 시간 전에 발급된 것처럼 만듦
    try:
        key = ISSUER.issue_child_link_key("k1", "ch1", ["signup"], [], CLOCK.now() + timedelta(seconds=1))
    finally:
        CLOCK.value += timedelta(hours=1)
    with pytest.raises(MemberError) as error:
        VERIFIER.verify(_headers(key), {TokenKind.CHILD_LINK})
    assert error.value.code == "LINK_EXPIRED"


def test_missing_bearer_is_401():
    """토큰이 없으면 401."""
    with pytest.raises(MemberError) as error:
        VERIFIER.verify({}, {TokenKind.PARENT})
    assert error.value.status_code == 401


def _service_token(sub, aud="member", key=RSA):
    return jwt.encode({"sub": sub, "aud": aud, "exp": datetime.now(UTC) + timedelta(minutes=1)}, _pem(key),
                      algorithm="RS256")


def test_service_token_requires_allowed_caller_and_audience():
    """서비스 JWT는 허용 호출자 · aud · 서명이 모두 맞아야 통과함."""
    assert VERIFIER.verify(_headers(_service_token("course-service")), {TokenKind.SERVICE}).subject == "course-service"
    for bad in (_service_token("other"), _service_token("course-service", aud="x"),
                _service_token("course-service", key=rsa.generate_private_key(65537, 2048))):
        with pytest.raises(MemberError):
            VERIFIER.verify(_headers(bad), {TokenKind.SERVICE})


def test_human_token_cannot_call_internal():
    """사람 토큰은 내부 서비스 경로에서 거부됨."""
    token = ISSUER.issue_parent_tokens("p1", "c1", "d1", 900, 30).access.token
    with pytest.raises(MemberError):
        VERIFIER.verify(_headers(token), {TokenKind.SERVICE})


def test_gateway_claims_verifier_reads_headers():
    """Gateway 모드는 클레임 머리를 읽고 종류가 안 맞으면 거부함."""
    headers = {"x-claim-typ": "operator", "x-claim-sub": "op1", "x-claim-roles": "RIGHTS_HANDLER"}
    claims = GatewayClaimsVerifier().verify(headers, {TokenKind.OPERATOR})
    assert claims.roles == ("RIGHTS_HANDLER",)
    with pytest.raises(MemberError):
        GatewayClaimsVerifier().verify(headers, {TokenKind.PARENT})
    with pytest.raises(MemberError):
        GatewayClaimsVerifier().verify({}, {TokenKind.OPERATOR})


def test_child_link_key_carries_contract_claims():
    """자녀 링크 열쇠 클레임: 나들이 yaml(childLinkKey)대로 자녀 번호 · 부부 번호 · 수락한 부모님 번호 목록."""
    key = ISSUER.issue_child_link_key("k1", "ch1", ["signup"], ["p1"], CLOCK.now() + timedelta(hours=72), "couple-1")
    claims = jwt.decode(key, _pem(EC, public=True), algorithms=["ES256"], options={"verify_aud": False,
                                                                               "verify_iss": False})
    assert (claims["sub"], claims["couple_id"], claims["accepted_parent_ids"]) == ("ch1", "couple-1", ["p1"])
    unpaired = ISSUER.issue_child_link_key("k2", "ch1", ["signup"], [], CLOCK.now() + timedelta(hours=72))
    assert "couple_id" not in jwt.decode(unpaired, _pem(EC, public=True), algorithms=["ES256"],
                                         options={"verify_aud": False, "verify_iss": False})
