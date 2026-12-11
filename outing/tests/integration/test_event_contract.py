"""구독 사건 계약 시험: 회원 서비스 명세(yaml)의 E-2 예시를 나들이 구독 처리기에 그대로 넣어 받아들여지는지 확인함.

계약을 어긴 E-2(철회 종류 없음 · 모르는 종류 · 부부 번호 없음)는 삭제(ack)하지 않고 예외로 올려 재전달 · DLQ로 가야 함.
"""
import uuid

import pytest

from tests.contract.yaml_contract import contract_errors, event_schema, example_of

pytestmark = pytest.mark.integration
SPEC = "member-service-api.yaml"


def _e2(**override):
    schema = event_schema(SPEC, "CoupleConsentWithdrawnEvent")
    body = example_of(schema)
    assert contract_errors(schema, body) == [], "yaml 예시가 자기 틀을 만족하지 않음"
    body.update(override)
    body["event_id"] = str(uuid.uuid4())
    return body


def test_yaml_example_e2_is_acked_by_subscriber(world):
    assert world.workers.subscription_consumer.handler.handle(_e2()) == "ACKED"


@pytest.mark.parametrize("breaker", [
    {"withdrawal_type": None},
    {"withdrawal_type": "NOT_A_WITHDRAWAL_TYPE"},
    {"couple_id": None},
])
def test_e2_breaking_contract_is_not_acked(world, breaker):
    body = _e2()
    for key, value in breaker.items():
        if value is None:
            del body[key]
        else:
            body[key] = value
    with pytest.raises((KeyError, ValueError)):
        world.workers.subscription_consumer.handler.handle(body)


def test_consumer_does_not_delete_contract_breaking_e2(world):
    """계약 위반 E-2는 지워도 되는 메시지가 아님 → 재전달되고 최대 수신 횟수 뒤 DLQ(삭제하면 위치 삭제가 빠짐)."""
    body = _e2()
    del body["withdrawal_type"]
    assert world.workers.subscription_consumer._handle(body) is False
    assert world.workers.subscription_consumer._handle(_e2()) is True


def test_poison_e2_moves_to_dlq_and_reprocess_applies_it(world, settings):
    """계약 위반 E-2는 최대 수신 횟수(여기서는 2회) 뒤 DLQ로 가고, 계약에 맞게 고쳐 원래 대기열로 되돌리면 처리됨."""
    import dataclasses
    import json
    import time

    import boto3

    from app.infrastructure.sqs_queues import SqsSubscriptionQueue

    sqs = boto3.client("sqs", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    suffix = uuid.uuid4().hex[:8]
    dlq_url = sqs.create_queue(QueueName=f"pytest-outing-dlq-{suffix}")["QueueUrl"]
    dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    main_url = sqs.create_queue(QueueName=f"pytest-outing-main-{suffix}", Attributes={
        "VisibilityTimeout": "1",
        "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "2"})})["QueueUrl"]
    try:
        consumer = dataclasses.replace(world.workers.subscription_consumer,
                                       queue=SqsSubscriptionQueue(sqs, main_url))
        poison = _e2()
        del poison["withdrawal_type"]
        sqs.send_message(QueueUrl=main_url, MessageBody=json.dumps(poison))
        for _ in range(4):  # 수신 때마다 처리 실패 → 지우지 않음 → 가시성 1초 뒤 재전달 → 2회 초과 시 DLQ
            assert consumer.run_once() == 0
            time.sleep(1.2)
        moved = sqs.receive_message(QueueUrl=dlq_url, MaxNumberOfMessages=1, WaitTimeSeconds=1).get("Messages", [])
        assert len(moved) == 1 and json.loads(moved[0]["Body"])["event_id"] == poison["event_id"]
        # 재처리: 운영자가 본문을 계약에 맞게 고쳐 원래 대기열로 되돌림
        fixed = {**json.loads(moved[0]["Body"]), "withdrawal_type": "WITHDRAWAL"}
        sqs.send_message(QueueUrl=main_url, MessageBody=json.dumps(fixed))
        sqs.delete_message(QueueUrl=dlq_url, ReceiptHandle=moved[0]["ReceiptHandle"])
        assert consumer.run_once() == 1
        assert world.scalar("SELECT COUNT(*) FROM processed_event WHERE event_id = :e", e=poison["event_id"]) == 1
    finally:
        sqs.delete_queue(QueueUrl=main_url)
        sqs.delete_queue(QueueUrl=dlq_url)
