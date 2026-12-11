"""통합 시험 준비: 실제 MariaDB(로컬 compose) · moto(SNS · SQS · S3). AI_INTEGRATION=1일 때만 실행.

공용 대기열 · 주제를 더럽히지 않으려고 시험마다 전용 주제 · 대기열 · 버킷을 만들고 지움.
시험 데이터는 고유 지역 · 가명 번호 · 코스 번호로 만들고 끝나면 지움.
"""
import json
import os
import uuid

import pytest
from sqlalchemy import bindparam, text

TABLES_BY_PSEUDONYM = ("ranked_course", "recommendation_result", "walk_record", "comparison_group_assignment",
                       "consent_withdrawal", "couple_input")


def pytest_collection_modifyitems(config, items):
    if os.getenv("AI_INTEGRATION") == "1":
        return
    skip = pytest.mark.skip(reason="AI_INTEGRATION=1일 때만 실행(로컬 MariaDB · moto 필요)")
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def infra():
    from app.infrastructure.broker_clients import build_client_factory
    from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, build_engine
    from app.infrastructure.settings import load_settings

    settings = load_settings()
    engine = build_engine(settings.db_host, settings.db_port, settings.db_name, settings.db_user,
                          settings.db_password.get_secret_value(), 2)
    uow = MariaDbUnitOfWork(engine)
    with uow.connection() as conn:
        conn.execute(text("SELECT 1"))
    return {"settings": settings, "uow": uow, "factory": build_client_factory(settings), "engine": engine}


@pytest.fixture
def ids(infra):
    """고유 지역 · 가명 번호 · 코스 번호. 끝나면 이 시험이 만든 행을 모두 지움(아웃박스는 시작 뒤 생긴 행)."""
    tag = uuid.uuid4().hex[:10]
    made = {"region": f"IT-{tag}", "pids": [f"ps_it_{tag}_{n}" for n in range(3)],
            "courses": [str(uuid.uuid4()) for _ in range(3)], "events": []}
    with infra["engine"].connect() as conn:
        started = conn.execute(text("SELECT NOW(6)")).scalar()
    yield made
    many = {"p": made["pids"], "c": made["courses"], "e": made["events"] or ["-"]}
    with infra["engine"].begin() as conn:
        for table in TABLES_BY_PSEUDONYM:
            conn.execute(text(f"DELETE FROM {table} WHERE pseudonym_id IN :p")
                         .bindparams(bindparam("p", expanding=True)), many)
        for table in ("course_candidate", "region_weather_band"):
            conn.execute(text(f"DELETE FROM {table} WHERE region_code = :r"), {"r": made["region"]})
        conn.execute(text("DELETE FROM reason_sentence WHERE course_id IN :c")
                     .bindparams(bindparam("c", expanding=True)), many)
        conn.execute(text("DELETE FROM processed_event WHERE event_id IN :e")
                     .bindparams(bindparam("e", expanding=True)), many)
        conn.execute(text("DELETE FROM outbox WHERE created_at >= :t"), {"t": started})


@pytest.fixture
def broker(infra):
    """시험 전용 주제 · 구독 대기열(event_type 필터 없이 원본 전달) · 재계산 대기열 + 실패 대기열."""
    tag = uuid.uuid4().hex[:8]
    sqs, sns = infra["factory"]("sqs"), infra["factory"]("sns")
    dlq = sqs.create_queue(QueueName=f"ai-it-dlq-{tag}")["QueueUrl"]
    dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    redrive = json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "5"})
    recompute = sqs.create_queue(QueueName=f"ai-it-recompute-{tag}", Attributes={"RedrivePolicy": redrive})["QueueUrl"]
    sink = sqs.create_queue(QueueName=f"ai-it-sink-{tag}")["QueueUrl"]
    sink_arn = sqs.get_queue_attributes(QueueUrl=sink, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    topic = sns.create_topic(Name=f"ai-it-topic-{tag}")["TopicArn"]
    sns.subscribe(TopicArn=topic, Protocol="sqs", Endpoint=sink_arn, Attributes={"RawMessageDelivery": "true"})
    yield {"recompute": recompute, "dlq": dlq, "sink": sink, "topic": topic, "sqs": sqs, "sns": sns}
    for url in (recompute, dlq, sink):
        sqs.delete_queue(QueueUrl=url)
    sns.delete_topic(TopicArn=topic)


def drain(sqs, url: str, wait: int = 1) -> list[dict]:
    """대기열 메시지를 모두 꺼내 본문(JSON) 목록으로 반환하고 지움."""
    bodies = []
    while True:
        messages = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=wait,
                                       MessageAttributeNames=["All"]).get("Messages", [])
        if not messages:
            return bodies
        for message in messages:
            bodies.append(json.loads(message["Body"]))
            sqs.delete_message(QueueUrl=url, ReceiptHandle=message["ReceiptHandle"])
