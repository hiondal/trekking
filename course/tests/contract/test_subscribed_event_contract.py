"""구독 사건 계약 시험: AI 추천 명세(yaml)의 E-7 · E-8 · E-9 예시를 코스 구독 처리기에 넣어 받아들여지는지 확인함.

게시 쪽 틀(yaml)과 구독 쪽 DTO가 어긋나면(칸 이름 · 형식 변경) 이 시험이 먼저 깨짐.
"""

import json
import uuid

import pytest

from app.application.services.event_intake_service import HandleOutcome
from tests.contract.yaml_contract import contract_errors, event_schema, example_of
from tests.integration.test_course_flow import stack  # noqa: F401  (시험 틀 재사용)
from tests.integration.test_events_bundles_shelters import register

SPEC = "ai-recommend-service-api.yaml"


def _contract_event(schema_name: str, course_id: str) -> dict:
    """yaml 예시로 사건을 만들고 사건 번호 · 코스 번호만 이번 시험 값으로 바꿈."""
    schema = event_schema(SPEC, schema_name)
    example = example_of(schema)
    assert contract_errors(schema, example) == [], "yaml 예시가 자기 틀을 만족하지 않음"
    text = json.dumps(example)
    old_course = example["rankings"][0]["course_id"] if "rankings" in example else example["sentence_key"]["course_id"]
    body = json.loads(text.replace(old_course, course_id))
    body["event_id"] = str(uuid.uuid4())
    return body


@pytest.mark.parametrize("schema_name", ["RecommendationComputedEvent", "ReasonSentencePublishedEvent"])
def test_published_event_example_is_accepted_by_course_subscriber(stack, schema_name):  # noqa: F811
    services, client, priv = stack
    course_id = register(client, priv)
    event = _contract_event(schema_name, course_id)
    assert services.intake.handle_message(event) == HandleOutcome.APPLIED


def test_deleted_event_example_is_accepted_by_course_subscriber(stack):  # noqa: F811
    services, _, _ = stack
    event = event_schema(SPEC, "RecommendationDeletedEvent")
    body = example_of(event)
    body["event_id"] = str(uuid.uuid4())
    assert contract_errors(event, body) == []
    assert services.intake.handle_message(body) == HandleOutcome.APPLIED


def test_subscriber_rejects_event_that_breaks_contract_so_it_is_redelivered(stack):  # noqa: F811
    """필수 칸(rankings)이 빠진 E-7은 처리하지 않고 예외로 올려 대기열이 재전달 · DLQ로 보냄."""
    services, client, priv = stack
    event = _contract_event("RecommendationComputedEvent", register(client, priv))
    del event["rankings"]
    assert contract_errors(event_schema(SPEC, "RecommendationComputedEvent"), event) != []
    with pytest.raises((KeyError, ValueError)):
        services.intake.handle_message(event)
