"""실제 course_db · moto(S3 · SNS)를 쓰는 통합 시험: 등록 → 상세 → 통제 확인 → 묶음 발행 → 출발 확인.

환경변수(run.xml 값)가 없거나 DB · moto가 꺼져 있으면 건너뜀. 시험이 만든 코스는 끝에서 지움.
"""

import dataclasses
import json
import time
import uuid
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.application.models import ApiConfig
from app.domain.enums import OutboxChannel
from app.infrastructure.jwt_token_verifier import JwtTokenVerifier
from app.presentation.api import create_app

GPX = b"""<?xml version="1.0"?><gpx version="1.1" creator="t" xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>
<trkpt lat="37.60" lon="127.00"><ele>100</ele></trkpt><trkpt lat="37.605" lon="127.004"><ele>130</ele></trkpt>
<trkpt lat="37.61" lon="127.008"><ele>120</ele></trkpt></trkseg></trk></gpx>"""


@pytest.fixture(scope="module")
def stack():
    try:
        from app.bootstrap import create_service

        services = create_service()
        services.ops.readiness()
        ready = services.ops.readiness()
        if ready.status != "READY":
            pytest.skip("course_db · 구독 대기열이 준비되지 않음")
    except Exception as exc:  # 환경변수 누락 · 백킹서비스 꺼짐
        pytest.skip(f"통합 환경 없음: {type(exc).__name__}")
    private = ec.generate_private_key(ec.SECP256R1())
    pem_priv = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    pem_pub = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    services = dataclasses.replace(services, tokens=JwtTokenVerifier(pem_pub, pem_pub, "ES256"))
    client = TestClient(create_app(services, ApiConfig(bundle_static_enabled=True)), raise_server_exceptions=False)
    yield services, client, pem_priv
    from app.infrastructure.settings import load_settings

    s = load_settings()
    from app.infrastructure.database import create_db_engine

    engine = create_db_engine(s.db_host, s.db_port, s.db_name, s.db_user, s.db_password.get_secret_value(), 1)
    with engine.begin() as conn:  # 시험 코스 정리(이름 접두어 IT-로 한정, 코스 번호 칸이 있는 표를 모두 비움)
        ids = [r[0] for r in conn.execute(text("SELECT course_id FROM course WHERE course_name LIKE 'IT-%'")).all()]
        tables = [
            r[0]
            for r in conn.execute(
                text(
                    "SELECT table_name FROM information_schema.columns WHERE table_schema = DATABASE() "
                    "AND column_name = 'course_id' AND table_name <> 'course'"
                )
            ).all()
        ]
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for course_id in ids:
            for table in tables:
                conn.execute(text(f"DELETE FROM `{table}` WHERE course_id = :c"), {"c": course_id})
            conn.execute(text("DELETE FROM course WHERE course_id = :c"), {"c": course_id})
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


def token(priv, claims):
    """회원 서비스 토큰 모양(typ 포함)으로 서명함. roles가 있으면 운영자, couple_id가 있으면 부모님."""
    kind = "operator" if "roles" in claims else "parent" if "couple_id" in claims else None
    extra = {"typ": kind} if kind else {}
    return jwt.encode({**extra, **claims, "exp": int(time.time()) + 300}, priv, algorithm="ES256")


def payload(name, with_time=True):
    return {
        "course_name": name,
        "region_code": "SEOUL-NORTH",
        "measured_season": "WINTER",
        "checked_by": "현장담당",
        "checked_date": date.today().isoformat(),
        "photo_keys": [],
        "segments": [
            {
                "order": 1,
                "from_point_ref": "START",
                "to_point_ref": "END",
                "standard_minutes": 25 if with_time else None,
                "measured_by": "현장담당",
                "measured_date": date.today().isoformat(),
                "checkpoints": [],
            }
        ],
        "shelters": [
            {
                "client_ref": "s1",
                "shelter_type": "BENCH",
                "name": "입구 벤치",
                "is_off_course": False,
                "location": {"lat": 37.602, "lng": 127.001},
                "availability": "AVAILABLE",
                "photo_keys": [],
                "checked_by": "현장담당",
                "checked_date": date.today().isoformat(),
            }
        ],
        "control_sources": [{"source_type": "LOCAL_TRAIL_CLOSURE", "official_site_url": "https://example.org/notice"}],
    }


def test_registration_rejects_missing_standard_time_with_deficiencies(stack):
    _, client, priv = stack
    headers = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    response = client.post(
        "/admin/courses",
        headers=headers,
        data={"payload": json.dumps(payload(f"IT-{uuid.uuid4().hex[:6]}", with_time=False))},
        files={"gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    assert response.status_code == 422
    reasons = [d["reason"] for d in response.json()["deficiencies"]]
    assert "STANDARD_TIME_MISSING" in reasons


def test_registration_accepts_payload_sent_as_json_part_with_filename(stack):
    """I-18: 명세는 payload 조각을 application/json으로 정함. 브라우저 FormData + Blob은 filename을 붙여 보내므로
    파일 조각으로 와도 같은 JSON으로 읽어야 함(이전에는 400 string_type)."""
    _, client, priv = stack
    headers = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    body = json.dumps(payload(f"IT-{uuid.uuid4().hex[:6]}", with_time=False)).encode()
    response = client.post(
        "/admin/courses",
        headers=headers,
        files={"payload": ("blob", body, "application/json"), "gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    assert response.status_code == 422, response.text  # 읽힌 뒤 검사 탈락(400 형식 오류가 아님)
    assert "STANDARD_TIME_MISSING" in [d["reason"] for d in response.json()["deficiencies"]]


def test_registration_rejects_non_json_payload_part(stack):
    _, client, priv = stack
    headers = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    response = client.post(
        "/admin/courses",
        headers=headers,
        files={"payload": ("p.txt", b"not-json", "text/plain"), "gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    assert response.status_code == 400 and response.json()["code"] == "INVALID_REQUEST"


def test_register_detail_control_bundle_and_departure(stack):
    services, client, priv = stack
    operator = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    parent = {"Authorization": "Bearer " + token(priv, {"sub": "p1", "couple_id": "c-it", "device_id": "d1"})}
    service = {"Authorization": "Bearer " + token(priv, {"sub": "outing-service", "aud": "course"})}
    name = f"IT-{uuid.uuid4().hex[:6]}"
    created = client.post(
        "/admin/courses",
        headers=operator,
        data={"payload": json.dumps(payload(name))},
        files={"gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["course_id"]

    # 등록 직후 통제 확인 값이 없으므로 출발 확인은 '확인 불가'로 막음(통제 정보 없음 = 안전하지 않음)
    departure = client.get(f"/internal/courses/{course_id}/departure-check?bundle_version=0", headers=service)
    assert departure.status_code == 200 and departure.json()["departure_allowed"] is False
    assert departure.json()["block_reason"] == "CONTROL_UNVERIFIABLE"

    check = client.post(
        f"/admin/courses/{course_id}/control-checks",
        headers=operator,
        json={
            "source_type": "LOCAL_TRAIL_CLOSURE",
            "is_controlled": False,
            "official_notice_url": "https://example.org/notice",
            "checked_at": datetime.now(UTC).isoformat(),
        },
    )
    assert check.status_code == 200, check.text
    assert (
        client.get(f"/internal/courses/{course_id}/departure-check?bundle_version=0", headers=service).json()[
            "departure_allowed"
        ]
        is True
    )

    detail = client.get(f"/courses/{course_id}", headers=parent)
    assert detail.status_code == 200 and detail.json()["course_name"] == name

    saved = client.put(f"/courses/{course_id}/saved", headers=parent, json={"planned_date": None})
    assert saved.status_code == 200
    assert any(item["course_id"] == course_id for item in client.get("/courses/saved", headers=parent).json()["items"])

    for channel in (OutboxChannel.INNER_EVENT, OutboxChannel.SERVICE_EVENT):  # 묶음 발행 → 사건 발행
        for _ in range(3):
            services.relay.run_once(channel)
    manifest = client.get("/bundles/manifest.json")
    assert manifest.status_code == 200 and course_id in manifest.text


def test_shelter_report_is_idempotent_and_interest_is_deduplicated(stack):
    _, client, priv = stack
    operator = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    parent = {"Authorization": "Bearer " + token(priv, {"sub": "p2", "couple_id": "c-it2", "device_id": "d2"})}
    created = client.post(
        "/admin/courses",
        headers=operator,
        data={"payload": json.dumps(payload(f"IT-{uuid.uuid4().hex[:6]}"))},
        files={"gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    course_id = created.json()["course_id"]
    shelter_id = client.get(f"/courses/{course_id}", headers=parent).json()["shelters"][0]["shelter_id"]
    body = {"report_type": "LOCKED", "report_id": str(uuid.uuid4())}
    first = client.post(f"/courses/{course_id}/shelters/{shelter_id}/reports", headers=parent, json=body)
    again = client.post(f"/courses/{course_id}/shelters/{shelter_id}/reports", headers=parent, json=body)
    assert first.status_code == 201 and again.status_code == 201
    recheck = client.get("/admin/shelters/recheck-list", headers=operator).json()["items"]
    assert sum(1 for item in recheck if item["shelter_id"] == shelter_id) == 1  # 재전송이 제보를 두 번 세지 않음

    feature = {"feature_code": "COUPLE_PASS"}
    assert client.post("/courses/interests", headers=parent, json=feature).status_code == 200
    assert client.post("/courses/interests", headers=parent, json=feature).status_code == 200


def test_shelter_recheck_rejects_future_date_and_unknown_report_group(stack):
    _, client, priv = stack
    operator = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    parent = {"Authorization": "Bearer " + token(priv, {"sub": "p3", "couple_id": "c-it3", "device_id": "d3"})}
    created = client.post(
        "/admin/courses",
        headers=operator,
        data={"payload": json.dumps(payload(f"IT-{uuid.uuid4().hex[:6]}"))},
        files={"gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    course_id = created.json()["course_id"]
    shelter_id = client.get(f"/courses/{course_id}", headers=parent).json()["shelters"][0]["shelter_id"]
    url = f"/admin/shelters/{shelter_id}/rechecks"
    today = datetime.now(UTC).date()
    body = {"checked_date": today.isoformat(), "availability": "AVAILABLE", "photo_keys": ["k/a.jpg"]}
    future = dict(body, checked_date=(today + timedelta(days=30)).isoformat())
    response = client.post(url, headers=operator, json=future)
    assert response.status_code == 400 and response.json()["details"][0]["field"] == "checked_date"
    unknown = dict(body, resolved_report_group_ids=[str(uuid.uuid4())])
    response = client.post(url, headers=operator, json=unknown)
    assert response.status_code == 400 and response.json()["details"][0]["field"] == "resolved_report_group_ids"
