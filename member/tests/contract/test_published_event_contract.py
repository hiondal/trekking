"""발행 사건 계약 시험: 회원 서비스가 실제로 아웃박스에 적은 E-1 · E-2를 yaml 사건 틀로 검증함.

yaml(게시 계약)과 발행 코드가 어긋나면(칸 이름 · 형식 · 필수 칸 누락) 이 시험이 먼저 깨짐.
"""
import json
from datetime import datetime

from app.application.models.messaging import OutboxChannel, OutboxRecord, envelope
from tests.contract.yaml_contract import contract_errors, event_schema
from tests.integration.harness import harness  # noqa: F401,F811
from tests.integration.test_member_flow import _operator_headers, bearer

SPEC = "member-service-api.yaml"


def _published_bodies(h, event_type, pseudonym):
    """이번 부부의 아웃박스 사건을 사건 봉투 모양(발행되는 그대로)으로 돌려줌."""
    rows = h.sql("SELECT event_id, occurred_at, schema_version, payload FROM outbox "
                       "WHERE event_type = :t AND channel = 'SERVICE_EVENT'", t=event_type)
    bodies = []
    for event_id, occurred_at, version, payload in rows:
        data = json.loads(payload) if isinstance(payload, str) else payload
        if data and data.get("pseudonym_id") == pseudonym:
            at = occurred_at if isinstance(occurred_at, datetime) else datetime.fromisoformat(str(occurred_at))
            bodies.append(envelope(OutboxRecord(event_id, event_type, at.astimezone(), OutboxChannel.SERVICE_EVENT,
                                                data, schema_version=version)))
    return bodies


def test_e1_profile_changed_matches_published_contract(harness):  # noqa: F811
    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    harness.consent_and_pin(setup)
    pseudonym = harness.sql("SELECT pseudonym_id FROM couple WHERE couple_id = :c", c=family.couple_id)[0][0]
    bodies = _published_bodies(harness, "CoupleProfileChanged", pseudonym)
    assert len(bodies) == 1
    assert contract_errors(event_schema(SPEC, "CoupleProfileChangedEvent"), bodies[0]) == []


def test_e2_consent_withdrawn_matches_published_contract(harness):  # noqa: F811
    family = harness.signup("prepared")
    info, setup = harness.connect(family)
    tokens = harness.consent_and_pin(setup)
    request_id = harness.client.post("/me/rights-requests", headers=bearer(tokens["access_token"]),
                                     json={"request_type": "LOCATION_CONSENT_WITHDRAWAL"}).json()["request_id"]
    resolved = harness.client.post(f"/admin/rights-requests/{request_id}/resolution",
                                   headers=_operator_headers(harness),
                                   json={"identity_verified": True, "resolution_note": "철회 처리"})
    assert resolved.status_code == 200, resolved.text
    pseudonym = harness.sql("SELECT pseudonym_id FROM couple WHERE couple_id = :c", c=family.couple_id)[0][0]
    bodies = _published_bodies(harness, "CoupleConsentWithdrawn", pseudonym)
    assert len(bodies) == 1
    assert contract_errors(event_schema(SPEC, "CoupleConsentWithdrawnEvent"), bodies[0]) == []
