"""회원 서비스 통합 시험(실제 MariaDB · moto): 대리가입 → 동의 → 핀 → 권리 요청 · 내부 호출 · 사건 · 정리 작업."""
import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.infrastructure.settings import load_settings

OPERATOR_SEED = "seed/operators.json"


def bearer(token):
    """Bearer 머리."""
    return {"Authorization": f"Bearer {token}"}


def test_health_and_ready(harness):
    """/health 와 /ready 가 DB · 대기열 연결 상태를 알려 줌."""
    assert harness.client.get("/health").json()["status"] == "UP"
    ready = harness.client.get("/ready")
    assert ready.status_code == 200 and ready.json()["checks"] == {"database": "UP", "messaging": "UP"}


def test_registration_validation_errors(harness):
    """같은 번호 두 칸 · 형식 오류 · 동의 빠짐은 400 INVALID_INPUT."""
    c = harness.client
    base = {"child_phone_number": "01012345678", "child_phone_consent": True, "parents_notified": True,
            "parents": [{"phone_number": "01011112222", "appellation": "아버지"},
                        {"phone_number": "01033334444", "appellation": "어머니"}]}
    bad = [{**base, "child_phone_consent": False},
           {**base, "parents": [base["parents"][0], base["parents"][0]]},
           {**base, "parents": [{"phone_number": "0212345678", "appellation": "아버지"}, base["parents"][1]]}]
    for body in bad:
        r = c.post("/signup/registrations", json=body)
        assert r.status_code == 400 and r.json()["code"] == "INVALID_INPUT", body
        assert r.headers["X-Request-Id"] == r.json()["trace_id"]


def test_registration_sends_codes_and_hides_plain_phone_in_db(harness):
    """번호 등록 시 확인번호 문자가 나가고 DB에는 평문 번호가 없음."""
    family = harness.signup("registered")
    harness.relay()
    assert harness.sms_to(family.phones[0], "확인번호")
    plain = harness.sql("SELECT COUNT(*) FROM person WHERE CAST(phone_enc AS CHAR) LIKE :p", p=f"%{family.phones[0]}%")
    assert plain[0][0] == 0


def test_wrong_confirmation_code_reports_remaining_then_locks(harness):
    """확인번호가 틀리면 남은 횟수를 알리고 3회째에 잠김."""
    family = harness.signup("registered")
    codes = []
    for _ in range(3):
        r = harness.client.post("/signup/verifications/confirm", headers=family.link_headers,
                                json={"phone_number": family.phones[0], "verification_code": "000000"})
        codes.append((r.status_code, r.json().get("remaining_attempts")))
    assert codes[0] == (400, 2) and codes[1] == (400, 1)
    assert codes[2][0] in (400, 423)
    r = harness.client.post("/signup/verifications/confirm", headers=family.link_headers,
                            json={"phone_number": family.phones[0], "verification_code": "000000"})
    assert r.status_code == 423 and r.json()["code"] == "LOCKED" and "unlock_at" in r.json()


def test_profile_missing_field_is_422_with_details(harness):
    """빠진 항목은 422 VALIDATION_FAILED와 칸별 안내."""
    family = harness.signup("confirmed")
    r = harness.client.post("/signup/couple-profile", headers=family.link_headers, json={
        "couple_nickname": "쉬엄이네", "parents": [
            {"phone_number": family.phones[0], "age_band": "SIXTIES_EARLY"},
            {"phone_number": family.phones[1], "age_band": "SIXTIES_MID", "walking_pace": "GENTLE"}]})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_FAILED" and r.json()["details"]


def test_profile_rejects_emoji_nickname_and_bad_band(harness):
    """이모지 닉네임이나 칸 밖 연령대는 400."""
    family = harness.signup("confirmed")
    for nick, band in (("쉬엄😀", "SIXTIES_EARLY"), ("열한글자를넘는닉네임입니다요", "SIXTIES_EARLY"), ("쉬엄", "FORTIES")):
        r = harness.client.post("/signup/couple-profile", headers=family.link_headers, json={
            "couple_nickname": nick, "parents": [
                {"phone_number": family.phones[0], "age_band": band, "walking_pace": "STEADY"},
                {"phone_number": family.phones[1], "age_band": "SIXTIES_MID", "walking_pace": "GENTLE"}]})
        assert r.status_code == 400 and r.json()["code"] == "INVALID_INPUT"


def test_profile_before_both_confirmed_is_409(harness):
    """두 분 확인 전에는 부부 정보를 준비할 수 없고 부부도 만들어지지 않음."""
    family = harness.signup("registered")
    r = harness.client.post("/signup/couple-profile", headers=family.link_headers, json={
        "couple_nickname": "쉬엄", "parents": [
            {"phone_number": family.phones[0], "age_band": "SIXTIES_EARLY", "walking_pace": "STEADY"},
            {"phone_number": family.phones[1], "age_band": "SIXTIES_MID", "walking_pace": "GENTLE"}]})
    assert r.status_code == 409


def test_e1_not_emitted_before_consent_then_exactly_once(harness):
    """동의 전에는 E-1이 0건이고, 한 분 동의 후 1건이 적재됨. 시작 문자 2건 · 시작번호에 광고 없음."""
    family = harness.signup("prepared")
    assert harness.outbox_types(family.couple_id) == []
    harness.relay()
    text = harness.sms_to(family.phones[0], "시작번호")
    assert "번호를 등록해 주셨어요" in text
    info, setup = harness.connect(family)
    assert harness.outbox_types(family.couple_id) == []  # 동의 전
    harness.consent_and_pin(setup)
    assert harness.outbox_types(family.couple_id).count("CoupleProfileChanged") == 1


def test_consent_before_pin_required_and_pin_must_be_six_digits(harness):
    """동의 전 핀 설정은 409 CONSENT_REQUIRED, 숫자 6자리가 아니면 400."""
    family = harness.signup("prepared")
    _, setup = harness.connect(family)
    r = harness.client.post("/auth/pin", headers=setup, json={"pin": "123456"})
    assert r.status_code == 409 and r.json()["code"] == "CONSENT_REQUIRED"
    assert harness.client.post("/auth/pin", headers=setup, json={"pin": "12ab56"}).status_code == 400


def test_pin_failure_boundaries_four_five_six(harness):
    """핀 4회 틀림은 잠기지 않고, 5회째 423 LOCKED(unlock_at), 잠긴 중 6번째도 423이며 맞는 핀도 거부됨."""
    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    harness.consent_and_pin(setup)
    c, device = harness.client, info["device_id"]
    remaining = []
    for _ in range(4):
        r = c.post("/auth/pin-login", json={"device_id": device, "pin": "000000"})
        assert r.status_code == 400 and r.json()["code"] == "CODE_MISMATCH"
        remaining.append(r.json()["remaining_attempts"])
    assert remaining == [4, 3, 2, 1]
    fifth = c.post("/auth/pin-login", json={"device_id": device, "pin": "000000"})
    assert fifth.status_code == 423 and fifth.json()["code"] == "LOCKED" and fifth.json()["unlock_at"]
    sixth = c.post("/auth/pin-login", json={"device_id": device, "pin": "000000"})
    assert sixth.status_code == 423
    assert c.post("/auth/pin-login", json={"device_id": device, "pin": "123456"}).status_code == 423


def test_pin_login_refresh_rotation_and_reuse_detection(harness):
    """핀 로그인 → 갱신 토큰 교체 → 이전 토큰 재사용은 401로 막히고 저장된 토큰이 폐기됨(G-7)."""
    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    harness.consent_and_pin(setup)
    c, device = harness.client, info["device_id"]
    login = c.post("/auth/pin-login", json={"device_id": device, "pin": "123456"})
    assert login.status_code == 200
    first_refresh = login.json()["refresh_token"]
    rotated = c.post("/auth/token/refresh", json={"device_id": device, "refresh_token": first_refresh})
    assert rotated.status_code == 200 and rotated.json()["refresh_token"] != first_refresh
    reused = c.post("/auth/token/refresh", json={"device_id": device, "refresh_token": first_refresh})
    assert reused.status_code == 401 and reused.json()["code"] == "TOKEN_REUSED"
    assert c.post("/auth/token/refresh", json={"device_id": device,
                                                "refresh_token": rotated.json()["refresh_token"]}).status_code == 401
    assert c.get("/me/info", headers=bearer(login.json()["access_token"])).status_code == 200


def test_setup_token_cannot_open_parent_endpoints(harness):
    """연결 단계 토큰은 /me/* 에서 거부되고, 부모님 토큰 없는 요청도 401."""
    family = harness.signup("prepared")
    _, setup = harness.connect(family)
    assert harness.client.get("/me/info", headers=setup).status_code == 401
    assert harness.client.get("/me/info").status_code == 401


def test_internal_s1_s3_require_service_token_and_follow_consent(harness):
    """S-1 · S-3는 서비스 JWT만 받고, 동의 전 NONE → 한 분 동의 후 ONE이며 S-3에 기기 정보가 실림."""
    family = harness.signup("prepared")
    s = load_settings()
    key = _service_key()
    token = jwt.encode({"sub": s.internal_allowed_callers.split(",")[0], "aud": s.service_token_audience,
                        "exp": datetime.now(UTC) + timedelta(minutes=5)}, key, algorithm="RS256")
    url = f"/internal/couples/{family.couple_id}/walking-conditions"
    assert harness.client.get(url).status_code == 401
    before = harness.client.get(url, headers=bearer(token))
    assert before.status_code == 200 and before.json()["consent_status"] == "NONE"
    info, setup = harness.connect(family)
    harness.consent_and_pin(setup)
    after = harness.client.get(url, headers=bearer(token)).json()
    assert after["consent_status"] == "ONE" and after["pseudonym_id"].startswith("ps_")
    assert "phone" not in str(after)
    targets = harness.client.get(f"/internal/couples/{family.couple_id}/notification-targets",
                                 headers=bearer(token))
    assert targets.status_code == 200 and "push_token" in str(targets.json())
    assert harness.client.get("/internal/couples/00000000-0000-0000-0000-000000000000/walking-conditions",
                              headers=bearer(token)).status_code == 404


def _service_key():
    from pathlib import Path

    return (Path(__file__).resolve().parents[3] / ".temp" / "local-keys" / "service-token-private.pem").read_text()


def test_operator_login_and_rights_flow(harness):
    """운영자 로그인(틀린 번호 401) → 권리 요청 접수 → 목록 → 처리 → 결과 문자 적재 · 중복 처리 409 · 역할 없는 운영자 403."""
    import re
    from pathlib import Path

    readme = (Path(OPERATOR_SEED).parent / "README.md").read_text(encoding="utf-8")
    c = harness.client
    assert c.post("/admin/auth/local-login", json={"operator_id": "ops-rights", "access_code": "wrongcode"}).status_code == 401
    code = re.search(r"ops-rights \| RIGHTS_HANDLER \| (\S+)", readme).group(1)
    admin = c.post("/admin/auth/local-login", json={"operator_id": "ops-rights", "access_code": code})
    assert admin.status_code == 200
    admin_headers = bearer(admin.json()["access_token"])

    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    tokens = harness.consent_and_pin(setup)
    submit = c.post("/me/rights-requests", headers=bearer(tokens["access_token"]),
                    json={"request_type": "CORRECTION", "memo": "정정해 주세요"})
    assert submit.status_code == 201
    rid = submit.json()["request_id"]
    listed = c.get("/admin/rights-requests", headers=admin_headers, params={"status": "RECEIVED"}).json()["requests"]
    assert rid in [r["request_id"] for r in listed]
    assert all("010" not in r["requester_phone_masked"].replace("010-", "") for r in listed)
    resolve = c.post(f"/admin/rights-requests/{rid}/resolution", headers=admin_headers,
                     json={"identity_verified": True, "resolution_note": "처리"})
    assert resolve.status_code == 200 and resolve.json()["status"] == "COMPLETED"
    assert c.post(f"/admin/rights-requests/{rid}/resolution", headers=admin_headers,
                  json={"identity_verified": True, "resolution_note": "다시"}).status_code == 409
    assert c.post(f"/admin/rights-requests/{rid}/resolution", headers=admin_headers,
                  json={"identity_verified": False, "resolution_note": "x"}).status_code in (400, 409)
    # 부모님 토큰은 운영자 창구에 못 들어감
    assert c.get("/admin/rights-requests", headers=bearer(tokens["access_token"])).status_code == 401
    course = re.search(r"ops-course \| COURSE_MANAGER \| (\S+)", readme).group(1)
    other = c.post("/admin/auth/local-login", json={"operator_id": "ops-course", "access_code": course})
    assert c.get("/admin/rights-requests", headers=bearer(other.json()["access_token"])).status_code == 403


def test_operator_lock_after_repeated_failures(harness):
    """운영자 로그인이 5회 틀리면 429 TOO_MANY_ATTEMPTS."""
    statuses = [harness.client.post("/admin/auth/local-login",
                                    json={"operator_id": "ops-course", "access_code": "bad-code-x"}).status_code
                for _ in range(7)]
    assert 429 in statuses
    harness.sql("DELETE FROM audit_log WHERE action = 'OPERATOR_LOGIN_FAILED'")


def test_child_connection_visibility_and_finish_notice_idempotent(harness):
    """자녀 연결 요청 → 수락 → 공개 켬 → 마침 사건 처리: 문자 작업 1건, 같은 사건 재처리는 0건, 금지 단어 없음."""
    import json

    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    tokens = harness.consent_and_pin(setup)
    parent = bearer(tokens["access_token"])
    c = harness.client
    marker = {"X-Device-Marker": "dm_pytest"}
    view = c.get("/child-link", headers={**family.link_headers, **marker})
    assert view.status_code == 200
    parent_id = next(p["parent_id"] for p in view.json()["parents"] if p["appellation"] == "아버지")
    assert c.post("/child-link/connection-requests", headers=family.link_headers, json={
        "parent_ids": [parent_id], "child_name": "김아들", "child_appellation": "큰아들"}).status_code == 201
    pending = c.get("/me/connection-requests", headers=parent).json()["requests"]
    assert c.post(f"/me/connection-requests/{pending[0]['request_id']}/response", headers=parent,
                  json={"accept": True}).json()["visibility_all_off"] is True
    child_id = harness.sql("SELECT child_id FROM child_connection WHERE parent_id = :p", p=parent_id)[0][0]
    # 켜기 전에는 문자 작업이 만들어지지 않음
    event = {"event_id": f"evt-{family.child_phone}", "event_type": "OutingFinished", "couple_id": family.couple_id,
             "completed_to_end": True, "rest_count": 3}
    before = harness.sql("SELECT COUNT(*) FROM outbox WHERE event_type = 'FinishNoticeSms'")[0][0]
    assert harness.services.finish_notice.handle(json.dumps({**event, "event_id": event["event_id"] + "-off"})) is True
    assert harness.sql("SELECT COUNT(*) FROM outbox WHERE event_type = 'FinishNoticeSms'")[0][0] == before
    for item in ("OUTING_FINISHED", "REST_COUNT"):
        assert c.patch("/me/visibility-settings", headers=parent,
                       json={"child_id": child_id, "item": item, "enabled": True}).status_code == 200
    assert harness.services.finish_notice.handle(json.dumps(event)) is True
    assert harness.services.finish_notice.handle(json.dumps(event)) is False
    after = harness.sql("SELECT COUNT(*) FROM outbox WHERE event_type = 'FinishNoticeSms'")[0][0]
    assert after == before + 1
    harness.relay()
    text = harness.sms_to(family.child_phone, "마치셨어요")
    assert "3번" in text
    assert not any(word in text for word in ("위치", "경로", "체력", "화장실"))
    # 형식이 틀린 사건은 처리하지 않고 예외로 올려 재전달 대상이 됨
    with pytest.raises(ValueError):
        harness.services.finish_notice.handle("not-json")


def test_disconnect_spouse_device_revokes_login_and_other_couple_is_forbidden(harness):
    """같은 부부의 기기는 끊을 수 있고(이후 로그인 401 DEVICE_DISCONNECTED), 다른 부부의 기기는 403."""
    stranger = harness.signup("prepared")
    stranger_info, stranger_setup = harness.connect(stranger, 0)
    harness.consent_and_pin(stranger_setup)
    family = harness.signup("prepared")
    info1, setup1 = harness.connect(family, 0)
    tokens1 = harness.consent_and_pin(setup1)
    info2, setup2 = harness.connect(family, 1)
    tokens2 = harness.consent_and_pin(setup2, pin="654321")
    c, parent = harness.client, bearer(tokens1["access_token"])
    listed = c.get("/devices/disconnectable", headers=parent).json()["devices"]
    assert [d["device_id"] for d in listed] == [info2["device_id"]]
    assert c.post(f"/devices/{stranger_info['device_id']}/disconnect", headers=parent).status_code == 403
    assert c.post(f"/devices/{info2['device_id']}/disconnect", headers=parent).status_code == 200
    login = c.post("/auth/pin-login", json={"device_id": info2["device_id"], "pin": "654321"})
    assert login.status_code == 401 and login.json()["code"] == "DEVICE_DISCONNECTED"
    assert c.get("/me/info", headers=bearer(tokens2["access_token"])).status_code == 401


def test_pending_cleanup_notice_then_delete(harness):
    """6일째 자녀 안내는 한 번만 나가고, 7일 지난 미동의 정보는 삭제되며 감사 기록이 남음."""
    family = harness.signup("prepared")
    harness.relay()
    soon = (datetime.now(UTC) + timedelta(hours=12)).replace(tzinfo=None)
    harness.sql("UPDATE person SET delete_scheduled_at = :t WHERE couple_id = :c", t=soon, c=family.couple_id)
    first = harness.services.pending_cleanup.run_once()
    second = harness.services.pending_cleanup.run_once()
    assert first.noticed == 2 and second.noticed == 0
    harness.relay()
    assert "내일 지워져요" in harness.sms_to(family.child_phone, "지워져요")
    past = (datetime.now(UTC) - timedelta(minutes=1)).replace(tzinfo=None)
    harness.sql("UPDATE person SET delete_scheduled_at = :t WHERE couple_id = :c", t=past, c=family.couple_id)
    result = harness.services.pending_cleanup.run_once()
    assert result.deleted >= 2
    assert harness.sql("SELECT COUNT(*) FROM person WHERE couple_id = :c", c=family.couple_id)[0][0] == 0
    assert harness.sql("SELECT COUNT(*) FROM audit_log WHERE reason = '7일 미동의'")[0][0] >= 2


def test_event_relay_publishes_to_topic_and_marks_sent(harness):
    """아웃박스 E-1이 실제 SNS 주제로 발행되어 SENT가 됨(moto)."""
    family = harness.signup("prepared")
    _, setup = harness.connect(family)
    harness.consent_and_pin(setup)
    harness.relay()
    rows = harness.sql("SELECT status FROM outbox WHERE channel = 'SERVICE_EVENT' AND event_type = 'CoupleProfileChanged' "
                       "ORDER BY occurred_at DESC LIMIT 1")
    assert rows[0][0] == "SENT"


def test_retention_cleanup_runs(harness):
    """보관 기간 정리가 표별 지운 수를 반환함."""
    result = harness.services.retention.run_once()
    assert isinstance(result, dict)


def _operator_headers(harness):
    import re
    from pathlib import Path

    readme = (Path(OPERATOR_SEED).parent / "README.md").read_text(encoding="utf-8")
    code = re.search(r"ops-rights \| RIGHTS_HANDLER \| (\S+)", readme).group(1)
    r = harness.client.post("/admin/auth/local-login", json={"operator_id": "ops-rights", "access_code": code})
    return bearer(r.json()["access_token"])


@pytest.mark.parametrize("request_type, expected", [
    ("LOCATION_CONSENT_WITHDRAWAL", "LOCATION_CONSENT_WITHDRAWAL"),
    ("OPTIONAL_CONSENT_OFF", "OPTIONAL_CONSENT_WITHDRAWAL"),
])
def test_e2_consent_withdrawn_payload_matches_contract(harness, request_type, expected):
    """E-2 CoupleConsentWithdrawn은 couple_id · pseudonym_id · withdrawal_type · consent_version을 싣고 발행됨(계약 필수 칸)."""
    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    tokens = harness.consent_and_pin(setup)
    c = harness.client
    rid = c.post("/me/rights-requests", headers=bearer(tokens["access_token"]),
                 json={"request_type": request_type}).json()["request_id"]
    resolve = c.post(f"/admin/rights-requests/{rid}/resolution", headers=_operator_headers(harness),
                     json={"identity_verified": True, "resolution_note": "철회 처리"})
    assert resolve.status_code == 200, resolve.text
    pseudonym = harness.sql("SELECT pseudonym_id FROM couple WHERE couple_id = :c", c=family.couple_id)[0][0]
    rows = [json.loads(p) if isinstance(p, str) else p for t, p in harness.sql(
        "SELECT event_type, payload FROM outbox WHERE event_type = 'CoupleConsentWithdrawn'") if pseudonym in str(p)]
    assert len(rows) == 1
    payload = rows[0]
    for field in ("couple_id", "pseudonym_id", "withdrawal_type", "consent_version"):
        assert payload.get(field) not in (None, ""), field
    assert payload["pseudonym_id"] == pseudonym and payload["withdrawal_type"] == expected
    requester = harness.sql("SELECT person_id FROM person WHERE phone_hash = :h", h=harness._hash(family.phones[0]))[0][0]
    assert payload["target_person_id"] == requester
    # 중계된 봉투에도 같은 칸이 있어야 함
    from datetime import UTC, datetime

    from app.application.models.messaging import OutboxChannel, OutboxRecord, envelope

    body = envelope(OutboxRecord("e", "CoupleConsentWithdrawn", datetime.now(UTC), OutboxChannel.SERVICE_EVENT, payload))
    assert {"event_id", "event_type", "occurred_at", "pseudonym_id", "couple_id"} <= body.keys()


def test_child_link_key_claims_include_couple_after_connection_accepted(harness):
    """연결 수락 뒤 발급된 자녀 링크 열쇠에 부부 번호 · 수락 부모님 클레임이 있음(나들이 verify_child_link 계약)."""
    import jwt

    family = harness.signup("prepared")

    def claims_of(raw):
        return jwt.decode(raw, options={"verify_signature": False})

    registered = claims_of(family.link_key)  # 부모님이 아직 부부로 묶이기 전 발급: 부부 번호 없음(응원 범위도 없음)
    assert "couple_id" not in registered and registered["accepted_parent_ids"] == []
    info, setup = harness.connect(family)
    parent = bearer(harness.consent_and_pin(setup)["access_token"])
    parent_id = next(p["parent_id"] for p in harness.client.get("/child-link", headers={**family.link_headers, "X-Device-Marker": "dm_claims"})
                     .json()["parents"] if p["appellation"] == "아버지")
    harness.client.post("/child-link/connection-requests", headers=family.link_headers, json={
        "parent_ids": [parent_id], "child_name": "김아들", "child_appellation": "큰아들"})
    request_id = harness.client.get("/me/connection-requests", headers=parent).json()["requests"][0]["request_id"]
    harness.client.post(f"/me/connection-requests/{request_id}/response", headers=parent, json={"accept": True})
    harness.relay()
    link = harness.sms_to(family.child_phone, "/c/")
    raw = link.split("/c/")[1].split()[0]
    accepted = claims_of(raw)
    assert accepted["couple_id"] == family.couple_id and accepted["accepted_parent_ids"] == [parent_id]


def test_current_consent_document_for_logged_in_parent(harness):
    """GET /consent-documents/{종류}: 로그인한 부모님은 현재 판(위치 포함)을 받고, 연결 단계 토큰 · 무토큰은 401, 모르는 종류는 404."""
    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    tokens = harness.consent_and_pin(setup)
    parent = bearer(tokens["access_token"])
    c = harness.client
    got = c.get("/consent-documents/LOCATION", headers=parent)
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["consent_type"] == "LOCATION" and body["version"] and body["title"] and body["summary"]
    assert body["effective_at"]
    latest = harness.sql("SELECT version FROM consent_terms WHERE consent_type = 'LOCATION' AND effective_at <= NOW(6) "
                         "ORDER BY effective_at DESC LIMIT 1")[0][0]
    assert body["version"] == latest
    before = harness.sql("SELECT COUNT(*) FROM consent_record")[0][0]
    assert c.get("/consent-documents/PERSONAL_INFO", headers=parent).status_code == 200
    assert harness.sql("SELECT COUNT(*) FROM consent_record")[0][0] == before  # 동의 기록은 하지 않음
    assert c.get("/consent-documents/LOCATION").status_code == 401
    assert c.get("/consent-documents/LOCATION", headers=setup).status_code == 401
    assert c.get("/consent-documents/UNKNOWN", headers=parent).status_code == 404


def test_internal_child_link_key_status_reports_revoked_and_wrong_child(harness):
    """나들이가 묻는 열쇠 상태: 살아 있으면 true, 폐기 · 다른 자녀 · 없는 열쇠는 false, 사람 토큰은 401."""
    family = harness.signup("prepared")
    claims = jwt.decode(family.link_key, options={"verify_signature": False})
    key_id, child_id = claims["key_id"], claims["sub"]
    s = load_settings()
    service = jwt.encode({"sub": s.internal_allowed_callers.split(",")[0], "aud": s.service_token_audience,
                          "exp": datetime.now(UTC) + timedelta(minutes=5)}, _service_key(), algorithm="RS256")
    url = f"/internal/child-link-keys/{key_id}"
    ask = lambda path, child: harness.client.get(path, params={"child_id": child}, headers=bearer(service))  # noqa: E731
    assert ask(url, child_id).json() == {"active": True}
    assert ask(url, "00000000-0000-0000-0000-000000000000").json() == {"active": False}
    assert ask("/internal/child-link-keys/00000000-0000-0000-0000-000000000000", child_id).json() == {"active": False}
    assert harness.client.get(url, params={"child_id": child_id}, headers=family.link_headers).status_code == 401
    harness.sql("UPDATE child_link_key SET revoked_at = UTC_TIMESTAMP() WHERE key_id = :k", k=key_id)
    assert ask(url, child_id).json() == {"active": False}


def test_consent_correction_saves_couple_nickname_with_space(harness):
    """본인 정보 고치기로 '솔바람 부부'(띄어쓰기 한 칸)가 저장되고, 두 칸 · 앞공백은 400."""
    c = harness.client
    family = harness.signup("prepared")
    _, setup = harness.connect(family)
    form = c.get("/consents/form", headers=setup).json()["consent_documents"]
    agreed = [{"consent_type": d["consent_type"], "version": d["version"], "agreed": True} for d in form]

    def submit(name):
        return c.post("/consents", headers=setup, json={
            "decision": "AGREE", "profile_confirmation": "CORRECT",
            "corrections": {"couple_nickname": name}, "consents": agreed})

    for bad in ("두  칸", " 앞공백", "뒤공백 ", "특수!", "열한글자이름입니다아아"):
        assert submit(bad).status_code in (400, 422), bad
    ok = submit("솔바람 부부")
    assert ok.status_code == 200, ok.text
    assert "솔바람 부부" in [r[0] for r in harness.sql("SELECT nickname FROM couple")]
