"""통합 시험 하네스: 실제 MariaDB(3308) · moto에 연결된 앱과 대리가입 흐름 도우미. 백킹서비스가 없으면 시험을 건너뜀."""
import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

import boto3
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.bootstrap import create_service
from app.infrastructure.database import create_database_url
from app.infrastructure.settings import load_settings
from app.presentation.api import create_app

SMS_FILE = Path(load_settings().sms_local_outbox_file)


@dataclass
class Family:
    """한 번의 대리가입 결과."""

    child_phone: str
    phones: list[str]
    link_key: str
    couple_id: str = ""
    persons: dict | None = None

    @property
    def link_headers(self):
        """자녀 링크 열쇠 머리."""
        return {"Authorization": f"Bearer {self.link_key}"}


class Harness:
    """앱 · DB 접속 · 문자 파일 읽기 도우미."""

    def __init__(self):
        self.settings = load_settings()
        self.services = create_service()
        self.app = create_app(self.services)
        self.client = TestClient(self.app)
        self.engine = create_engine(create_database_url(self.settings, migration=True))

    def sql(self, statement, **params):
        """검증용 SQL(마이그레이션 계정)을 실행해 모든 행을 반환함."""
        with self.engine.begin() as conn:
            result = conn.execute(text(statement), params)
            return result.all() if result.returns_rows else []

    def sms_to(self, phone, word):
        """가짜 발송 파일에서 해당 번호의 가장 최근 문자를 찾음."""
        if not SMS_FILE.exists():
            return None
        for line in reversed(SMS_FILE.read_text(encoding="utf-8").splitlines()):
            row = json.loads(line)
            if row["to"] == phone and word in row["text"]:
                return row["text"]
        return None

    def relay(self):
        """문자 작업과 사건을 한 번씩 중계함."""
        self.services.sms.relay_once()
        self.services.event_relay.relay_once()

    def new_phones(self):
        """충돌하지 않는 번호 3개(자녀 · 부모 2)를 만듦."""
        n = random.randint(10_000_000, 99_999_999)
        return f"010{n}", f"010{n + 1}", f"010{n + 2}"

    def signup(self, until="registered"):
        """대리가입을 until 단계까지 진행함: registered · confirmed · prepared."""
        child, p1, p2 = self.new_phones()
        c = self.client
        r = c.post("/signup/registrations", json={
            "child_phone_number": child, "child_phone_consent": True, "parents_notified": True,
            "parents": [{"phone_number": p1, "appellation": "아버지"}, {"phone_number": p2, "appellation": "어머니"}]})
        assert r.status_code == 201, r.text
        family = Family(child, [p1, p2], r.json()["child_link_key"])
        if until == "registered":
            return family
        self.relay()
        for phone in (p1, p2):
            code = re.search(r"(\d{6})", self.sms_to(phone, "확인번호")).group(1)
            assert c.post("/signup/verifications/confirm", headers=family.link_headers,
                          json={"phone_number": phone, "verification_code": code}).status_code == 200
        if until == "confirmed":
            return family
        r = c.post("/signup/couple-profile", headers=family.link_headers, json={
            "couple_nickname": "쉬엄이네", "region_code": "SEOUL", "parents": [
                {"phone_number": p1, "age_band": "SIXTIES_EARLY", "walking_pace": "STEADY"},
                {"phone_number": p2, "age_band": "SIXTIES_MID", "walking_pace": "GENTLE"}]})
        assert r.status_code == 201, r.text
        rows = self.sql("SELECT person_id, couple_id FROM person WHERE registered_by_child_id = "
                        "(SELECT child_id FROM child WHERE phone_hash = :h)", h=self._hash(child))
        family.couple_id = rows[0][1]
        family.persons = {"p1": rows[0][0], "p2": rows[1][0]}
        return family

    def _hash(self, phone):
        from app.infrastructure.field_cipher import FieldCipher

        s = self.settings
        cipher = FieldCipher(s.field_encryption_key.get_secret_value(), s.field_encryption_key_version,
                             s.search_hash_key.get_secret_value().encode())
        return cipher.search_hash(phone)

    def connect(self, family, index=0):
        """시작번호로 첫 연결을 하고 (first-connection 응답, 연결 단계 머리)를 반환함."""
        self.relay()
        phone = family.phones[index]
        code = re.search(r"시작번호: (\d+)", self.sms_to(phone, "시작번호")).group(1)
        r = self.client.post("/auth/first-connection", json={
            "phone_number": phone, "start_code": code,
            "device": {"platform": "ANDROID", "model": "pytest", "push_token": f"tok-{phone}"}})
        assert r.status_code == 200, r.text
        return r.json(), {"Authorization": f"Bearer {r.json()['setup_token']}"}

    def consent_and_pin(self, setup_headers, pin="123456"):
        """동의를 모두 하고 핀을 정해 토큰 응답을 반환함."""
        form = self.client.get("/consents/form", headers=setup_headers).json()["consent_documents"]
        r = self.client.post("/consents", headers=setup_headers, json={
            "decision": "AGREE", "profile_confirmation": "CONFIRMED",
            "consents": [{"consent_type": d["consent_type"], "version": d["version"], "agreed": True} for d in form]})
        assert r.status_code == 200, r.text
        r = self.client.post("/auth/pin", headers=setup_headers, json={"pin": pin})
        assert r.status_code == 200, r.text
        return r.json()

    def outbox_types(self, couple_id=None, **_):
        """부부의 가명 번호가 든 서비스 사건 종류 목록."""
        pseudonym = self.sql("SELECT pseudonym_id FROM couple WHERE couple_id = :c", c=couple_id)[0][0]
        rows = self.sql("SELECT event_type, payload FROM outbox WHERE channel = 'SERVICE_EVENT'")
        return [t for t, p in rows if p and pseudonym in str(p)]


@pytest.fixture(scope="session")
def harness():
    """백킹서비스에 연결할 수 없으면 통합 시험을 건너뜀."""
    try:
        h = Harness()
        h.sql("SELECT 1")
        boto3.client("sqs", region_name=h.settings.aws_region, endpoint_url=h.settings.aws_endpoint_url).list_queues()
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"백킹서비스 연결 불가: {type(error).__name__}")
    return h
