"""실제 course_db를 쓰는 서비스 시험: 구독 사건(E-2 · E-7 · E-8 · E-9), 묶음 5MB 한도, 일일 쉼터 기한 점검."""

import json
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.application.models.common import UnsupportedSchemaError
from app.application.services.bundle_service import BundleOversizeError, BundleService
from app.application.services.event_intake_service import HandleOutcome
from app.domain.enums import ShelterCheckStatus
from app.infrastructure.database import create_db_engine
from app.infrastructure.settings import load_settings
from tests.integration.test_course_flow import GPX, payload, stack, token  # noqa: F401  (stack 시험 틀 재사용)

SEED = json.loads(
    (__import__("pathlib").Path(__file__).resolve().parents[2] / "seed" / "config_entries.json").read_text("utf-8")
)
KEY = {"weather_band": "MILD", "stage": 1, "season": "WINTER"}
NOW_ISO = "2026-12-11T00:00:00Z"


@pytest.fixture(scope="module")
def engine(stack):  # noqa: F811
    s = load_settings()
    return create_db_engine(s.db_host, s.db_port, s.db_name, s.db_user, s.db_password.get_secret_value(), 2)


def register(client, priv, **override):
    operator = {"Authorization": "Bearer " + token(priv, {"sub": "op1", "roles": ["COURSE_MANAGER"]})}
    body = payload(f"IT-{uuid.uuid4().hex[:6]}")
    body.update(override)
    response = client.post(
        "/admin/courses",
        headers=operator,
        data={"payload": json.dumps(body)},
        files={"gpx_file": ("a.gpx", GPX, "application/gpx+xml")},
    )
    assert response.status_code == 201, response.text
    return response.json()["course_id"]


def count(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def event(kind, **fields):
    return {"event_id": str(uuid.uuid4()), "event_type": kind, "schema_version": 1, "occurred_at": NOW_ISO, **fields}


def computed(pseudonym, course_id, at, version=1):
    return event(
        "RecommendationComputed",
        pseudonym_id=pseudonym,
        region_code="SEOUL-NORTH",
        computed_at=at,
        weight_version="w1",
        input_version={"candidate_version": version},
        rankings=[
            {
                "rank": 1,
                "course_id": course_id,
                "score": 0.9,
                "sentence_key": {"course_id": course_id, **KEY},
                "sentence_type": "AI",
            }
        ],
    )


def test_event_e7_e8_replace_ignore_old_and_delete(stack, engine):  # noqa: F811
    services, client, priv = stack
    course_id, pseudonym = register(client, priv), f"ps_it_{uuid.uuid4().hex[:8]}"
    intake = services.intake
    newer = computed(pseudonym, course_id, "2026-12-11T01:00:00Z")
    assert intake.handle_message(newer) == HandleOutcome.APPLIED
    assert intake.handle_message(newer) == HandleOutcome.SKIPPED_DUPLICATE  # 같은 사건 번호는 건너뜀
    older = computed(pseudonym, course_id, "2026-12-11T00:30:00Z")
    assert intake.handle_message(older) == HandleOutcome.SKIPPED_STALE  # 늦게 도착한 옛 결과는 사본 유지
    count_sql = "SELECT COUNT(*) FROM recommendation_view WHERE pseudonym_id = :p"
    assert count(engine, count_sql, p=pseudonym) == 1
    deleted = event("RecommendationDeleted", pseudonym_id=pseudonym, deleted_at="2026-12-11T02:00:00Z")
    assert intake.handle_message(deleted) == HandleOutcome.APPLIED
    assert count(engine, count_sql, p=pseudonym) == 0


def test_event_e9_sentence_newer_only_and_schema_errors(stack):  # noqa: F811
    services, client, priv = stack
    course_id = register(client, priv)
    key = {"course_id": course_id, **KEY}
    first = event(
        "ReasonSentencePublished",
        sentence_key=key,
        sentence="쉬어 가기 좋아요",
        sentence_type="AI",
        generated_at="2026-12-11T01:00:00Z",
    )
    old = event(
        "ReasonSentencePublished",
        sentence_key=key,
        sentence="옛 문장",
        sentence_type="AI",
        generated_at="2026-12-11T00:00:00Z",
    )
    assert services.intake.handle_message(first) == HandleOutcome.APPLIED
    assert services.intake.handle_message(old) == HandleOutcome.SKIPPED_STALE
    bad_version = {
        **event("ReasonSentencePublished", sentence_key=key, sentence_type="AI", generated_at=NOW_ISO),
        "schema_version": 99,
    }
    with pytest.raises(UnsupportedSchemaError):  # 확인 응답을 하지 않아 대기열이 다시 전달하게 둠
        services.intake.handle_message(bad_version)
    with pytest.raises(KeyError):
        services.intake.handle_message(event("ReasonSentencePublished", sentence_type="AI"))
    assert services.intake.handle_message(event("SomethingElse")) == HandleOutcome.IGNORED


@pytest.mark.parametrize(
    "withdrawal,view_left,saved_left,interest_left",
    [("WITHDRAWAL", 0, 0, 0), ("FITNESS_CONSENT_WITHDRAWAL", 0, 1, 1), ("OPTIONAL_CONSENT_WITHDRAWAL", 1, 1, 1)],
)
def test_event_e2_cleanup_scope_and_idempotency(stack, engine, withdrawal, view_left, saved_left, interest_left):  # noqa: F811
    services, client, priv = stack
    course_id = register(client, priv)
    pseudonym, couple = f"ps_it_{uuid.uuid4().hex[:8]}", str(uuid.uuid4())
    parent = {"Authorization": "Bearer " + token(priv, {"sub": "p9", "couple_id": couple, "device_id": "d"})}
    services.intake.handle_message(computed(pseudonym, course_id, "2026-12-11T01:00:00Z"))
    assert client.put(f"/courses/{course_id}/saved", headers=parent, json={"planned_date": None}).status_code == 200
    assert client.post("/courses/interests", headers=parent, json={"feature_code": "COUPLE_PASS"}).status_code == 200
    message = event(
        "CoupleConsentWithdrawn",
        couple_id=couple,
        pseudonym_id=pseudonym,
        withdrawal_type=withdrawal,
        target_person_id=str(uuid.uuid4()),
        consent_version=3,
    )
    assert services.intake.handle_message(message) == HandleOutcome.APPLIED
    assert services.intake.handle_message(message) == HandleOutcome.SKIPPED_DUPLICATE
    assert count(engine, "SELECT COUNT(*) FROM recommendation_view WHERE pseudonym_id = :p", p=pseudonym) == view_left
    assert count(engine, "SELECT COUNT(*) FROM saved_course WHERE couple_id = :c", c=couple) == saved_left
    assert count(engine, "SELECT COUNT(*) FROM pass_interest WHERE couple_id = :c", c=couple) == interest_left
    with engine.begin() as conn:  # 시험 데이터 정리
        for table in ("saved_course", "pass_interest"):
            conn.execute(text(f"DELETE FROM {table} WHERE couple_id = :c"), {"c": couple})
        conn.execute(text("DELETE FROM recommendation_view WHERE pseudonym_id = :p"), {"p": pseudonym})


class MemoryStorage:
    """묶음 저장소 대체(시험 전용): 올린 파일을 기록해 한도 초과 때 올리지 않았음을 확인함."""

    def __init__(self):
        self.files = {}

    def put(self, path, data, cache_control):
        raise AssertionError("한도를 넘으면 올리면 안 됨")

    def read(self, path):
        return self.files.get(path)

    def invalidate(self, paths):
        return None


class TinyLimitConfig:
    def get_snapshot(self):
        return {**SEED, "bundle_max_bytes": 100}

    def get_fresh_snapshot(self):
        return self.get_snapshot()


def test_bundle_over_limit_is_not_published_and_previous_version_kept(stack):  # noqa: F811
    services, client, priv = stack
    course_id = register(client, priv)
    real = services.bundles
    tiny = BundleService(
        real._courses,
        real._regions,
        MemoryStorage(),
        real._photos,
        real._outbox,
        real._uow,
        real._clock,
        TinyLimitConfig(),
    )
    with pytest.raises(BundleOversizeError):
        tiny.publish_course(course_id)
    with real._uow.transaction():
        assert real._courses.get(course_id).bundle_version == 0  # 이전 판(없음) 유지


def test_daily_shelter_check_marks_overdue_once_per_run(stack, engine):  # noqa: F811
    services, client, priv = stack
    old = (date.today() - timedelta(days=220)).isoformat()  # 기한(6개월) 지남
    shelters = payload("x")["shelters"]
    shelters[0]["checked_date"] = old
    course_id = register(client, priv, shelters=shelters)
    run_id = f"it-run-{uuid.uuid4().hex[:8]}"
    before = count(engine, "SELECT COUNT(*) FROM outbox WHERE event_type = 'ShelterCheckMeasured'")
    first = services.shelter_check.run_daily_check(run_id)
    again = services.shelter_check.run_daily_check(run_id)
    assert first.overdue_shelter_ids and first.overdue_shelter_ids == again.overdue_shelter_ids
    assert count(engine, "SELECT COUNT(*) FROM outbox WHERE event_type = 'ShelterCheckMeasured'") == before + 1
    status = count(engine, "SELECT check_status FROM shelter WHERE course_id = :c AND client_ref = 's1'", c=course_id)
    assert status == ShelterCheckStatus.RECHECKING.value
