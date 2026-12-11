"""바깥 어댑터 시험: 차단기, 공공데이터 응답 해석, 기상청 · 두루누비 변환, 토큰 검증, 회원 클라이언트.

HTTP는 시험용 전송 대체."""

from datetime import UTC, datetime

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app.application.models.common import CourseError, DependencyUnavailableError
from app.domain.enums import FitnessLevel, WarningType
from app.infrastructure.http_member_client import HttpMemberClient
from app.infrastructure.jwt_token_verifier import JwtTokenVerifier
from app.infrastructure.kma_weather_client import KmaWeatherClient
from app.infrastructure.public_data_client import PublicDataClient, items_of
from app.infrastructure.public_trail_catalogs import DurunubiTrailCatalog
from app.infrastructure.resilience import CircuitBreaker

NOW = datetime(2026, 12, 11, 3, 0, tzinfo=UTC)


class FixedClock:
    def now(self):
        return NOW


def key_pair():
    private = ec.generate_private_key(ec.SECP256R1())
    priv = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    pub = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return priv, pub


def client_with(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_breaker_opens_after_threshold_and_recovers():
    clock = {"t": 0.0}
    breaker = CircuitBreaker("x", 2, 10, lambda: clock["t"])

    def fail():
        raise DependencyUnavailableError("fail")

    for _ in range(2):
        with pytest.raises(DependencyUnavailableError):
            breaker.call(fail)
    assert breaker.is_open
    with pytest.raises(DependencyUnavailableError, match="차단기 열림"):
        breaker.call(lambda: 1)
    clock["t"] = 11.0
    assert breaker.call(lambda: 7) == 7
    assert not breaker.is_open


def test_public_data_error_message_never_contains_key():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "OpenAPI_ServiceResponse": {
                    "cmmMsgHeader": {"returnReasonCode": "30", "errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}
                }
            },
        )

    client = PublicDataClient("SECRET-KEY-VALUE", CircuitBreaker("p", 5, 60), client_with(handler))
    with pytest.raises(DependencyUnavailableError) as error:
        client.get("https://example.test/x", {}, 1.0)
    assert "SECRET-KEY-VALUE" not in str(error.value)
    assert "30" in str(error.value)


def test_public_data_missing_key_and_timeout():
    with pytest.raises(DependencyUnavailableError, match="인증키"):
        PublicDataClient("", CircuitBreaker("p", 5, 60)).get("https://example.test", {}, 1.0)

    def slow(request):
        raise httpx.ReadTimeout("t", request=request)

    with pytest.raises(DependencyUnavailableError, match="시간 초과"):
        PublicDataClient("k", CircuitBreaker("p", 5, 60), client_with(slow)).get("https://example.test", {}, 1.0)


def test_items_of_normalizes_single_and_empty():
    assert items_of({"items": {"item": {"a": 1}}}) == [{"a": 1}]
    assert items_of({"items": ""}) == []
    assert items_of({"items": {"item": [{"a": 1}, {"a": 2}]}}) == [{"a": 1}, {"a": 2}]


def test_kma_client_converts_forecast_and_warnings():
    forecast = [
        {"category": "TMX", "fcstDate": "20261211", "fcstValue": "8.0"},
        {"category": "TMN", "fcstDate": "20261211", "fcstValue": "-2.0"},
        {"category": "POP", "fcstDate": "20261211", "fcstValue": "60"},
        {"category": "WSD", "fcstDate": "20261211", "fcstValue": "4.5"},
        {"category": "PTY", "fcstDate": "20261211", "fcstValue": "1"},
    ]
    warnings = [
        {"title": "강풍주의보 발표", "tmFc": "202612110100", "tmSeq": "1"},
        {"title": "호우주의보 발표", "tmFc": "202612101000", "tmSeq": "1"},
        {"title": "호우주의보 해제", "tmFc": "202612110200", "tmSeq": "2"},
    ]

    def handler(request):
        body = {"items": {"item": forecast if "getVilageFcst" in str(request.url) else warnings}}
        return httpx.Response(200, json={"response": {"header": {"resultCode": "00"}, "body": body}})

    kma = KmaWeatherClient(
        PublicDataClient("k", CircuitBreaker("w", 5, 60), client_with(handler)), "https://kma.test", "109", FixedClock()
    )
    reading = kma.fetch("SEOUL-NORTH", 61, 129, 3.0)
    assert reading.max_temperature_c == 8.0 and reading.min_temperature_c == -2.0
    assert reading.max_precip_probability == 60 and reading.has_precipitation is True
    assert reading.warning_types == [WarningType.STRONG_WIND]  # 호우는 해제가 최신이라 빠짐


def test_kma_empty_forecast_is_failure_not_clear_sky():
    def handler(request):
        return httpx.Response(200, json={"response": {"header": {"resultCode": "00"}, "body": {"items": ""}}})

    kma = KmaWeatherClient(
        PublicDataClient("k", CircuitBreaker("w", 5, 60), client_with(handler)), "https://kma.test", "109", FixedClock()
    )
    with pytest.raises(DependencyUnavailableError):
        kma.fetch("SEOUL-NORTH", 61, 129, 3.0)


def test_durunubi_filters_by_query():
    items = [
        {"crsIdx": "1", "crsKorNm": "북한산 둘레길", "sigun": "서울"},
        {"crsIdx": "2", "crsKorNm": "제주 올레", "sigun": "제주"},
    ]

    def handler(request):
        return httpx.Response(
            200, json={"response": {"header": {"resultCode": "0000"}, "body": {"items": {"item": items}}}}
        )

    # 두루누비는 정상 코드가 0000이므로 공통 성공 코드 집합에 포함돼야 함
    catalog = DurunubiTrailCatalog(
        PublicDataClient("k", CircuitBreaker("d", 5, 60), client_with(handler)), "https://d.test", "app"
    )
    result = catalog.fetch("SEOUL-NORTH", "북한산", 3.0)
    assert [r.trail_ref for r in result] == ["durunubi:1"] and result[0].kogl_type == 1


def test_jwt_verifier_human_service_and_forbidden():
    priv, pub = key_pair()
    verifier = JwtTokenVerifier(pub, pub, "ES256")
    now = int(datetime.now(UTC).timestamp())
    human = jwt.encode({"sub": "p1", "couple_id": "c1", "exp": now + 60}, priv, algorithm="ES256")
    service = jwt.encode({"sub": "outing-service", "aud": "course", "exp": now + 60}, priv, algorithm="ES256")
    expired = jwt.encode({"sub": "p1", "exp": now - 10}, priv, algorithm="ES256")
    assert verifier.verify_human(human)["couple_id"] == "c1"
    assert verifier.verify_service(service).subject == "outing-service"
    with pytest.raises(CourseError) as forbidden:
        verifier.verify_service(human)
    assert forbidden.value.status_code == 403
    with pytest.raises(CourseError) as unauthorized:
        verifier.verify_human(expired)
    assert unauthorized.value.status_code == 401
    with pytest.raises(CourseError):
        JwtTokenVerifier("", "", "ES256").verify_human(human)


def rsa_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    pub = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return priv, pub


def test_jwt_verifier_uses_separate_algorithms_for_human_and_service_tokens():
    """사람 토큰은 ES256, 서비스 토큰은 RS256처럼 알고리즘과 키 쌍이 달라도 각각 검증함."""
    human_priv, human_pub = key_pair()
    service_priv, service_pub = rsa_pair()
    verifier = JwtTokenVerifier(human_pub, service_pub, "ES256", "RS256")
    now = int(datetime.now(UTC).timestamp())
    human = jwt.encode({"sub": "p1", "couple_id": "c1", "exp": now + 60}, human_priv, algorithm="ES256")
    service = jwt.encode(
        {"sub": "outing-service", "aud": "course", "exp": now + 60}, service_priv, algorithm="RS256"
    )
    assert verifier.verify_human(human)["sub"] == "p1"
    assert verifier.verify_service(service).subject == "outing-service"
    with pytest.raises(CourseError) as wrong:
        verifier.verify_service(jwt.encode({"sub": "x", "aud": "course", "exp": now + 60}, human_priv, "ES256"))
    assert wrong.value.status_code == 401


def test_member_client_signs_with_service_algorithm():
    priv, pub = rsa_pair()
    seen = {}

    def ok(request):
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(500)

    member = HttpMemberClient("https://m.test", priv, "RS256", 60, CircuitBreaker("m", 5, 60), client_with(ok))
    with pytest.raises(DependencyUnavailableError):
        member.get_walking_condition("c1", 1.0)
    claims = jwt.decode(seen["auth"].split()[1], pub, algorithms=["RS256"], audience="member")
    assert claims["sub"] == "course-service"


def test_member_client_parses_and_maps_failures():
    priv, pub = key_pair()
    seen = {}

    def ok(request):
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(
            200,
            json={
                "pseudonym_id": "ps_1",
                "consent_status": "BOTH_CONSENTED",
                "weaker_fitness_level": "LOW",
                "age_band": "60S",
                "region_code": "SEOUL-NORTH",
                "profile_version": 3,
            },
        )

    breaker = CircuitBreaker("m", 5, 60)
    member = HttpMemberClient("https://m.test", priv, "ES256", 60, breaker, client_with(ok))
    condition = member.get_walking_condition("c1", 1.0)
    assert condition.weaker_fitness_level == FitnessLevel.LOW and condition.profile_version == 3
    claims = jwt.decode(seen["auth"].split()[1], pub, algorithms=["ES256"], audience="member")
    assert claims["sub"] == "course-service"  # 호출자 이름 규약: {서비스}-service

    for status in (404, 500):
        failing = HttpMemberClient(
            "https://m.test",
            priv,
            "ES256",
            60,
            CircuitBreaker("m", 5, 60),
            client_with(lambda r, s=status: httpx.Response(s)),
        )
        with pytest.raises(DependencyUnavailableError):
            failing.get_walking_condition("c1", 1.0)
