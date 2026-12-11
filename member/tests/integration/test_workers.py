"""작업자 시험: 구독 대기열 소비(E-5 SNS 봉투)와 중계 · 정리 주기 1회 실행."""
import json
import threading
import uuid

import boto3

from app.presentation.workers.event_consumer import consume_once
from app.presentation.workers.outbox_relay_worker import run_relay_loop
from app.presentation.workers.pending_cleanup_job import run_cleanup_once


def test_consumer_processes_sns_wrapped_event_and_acks(harness):
    """대기열의 SNS 봉투 사건을 풀어 처리하고 지움. 처리한 사건 번호가 기록됨."""
    family = harness.signup("prepared")
    event_id = f"evt-{uuid.uuid4()}"
    body = {"event_id": event_id, "event_type": "OutingFinished", "couple_id": family.couple_id,
            "completed_to_end": False, "rest_count": 1}
    s = harness.settings
    sqs = boto3.client("sqs", region_name=s.aws_region, endpoint_url=s.aws_endpoint_url)
    sqs.send_message(QueueUrl=s.subscription_queue_url, MessageBody=json.dumps({"Message": json.dumps(body)}))
    for _ in range(40):  # 이전 시험이 남긴 잘못된 메시지가 앞서 올 수 있어 몇 차례 받음
        consume_once(harness.services, 10, 1)
        if harness.sql("SELECT COUNT(*) FROM processed_event WHERE event_id = :e", e=event_id)[0][0]:
            break
    assert harness.sql("SELECT COUNT(*) FROM processed_event WHERE event_id = :e", e=event_id)[0][0] == 1


def test_consumer_keeps_bad_message_unacked(harness):
    """형식이 틀린 메시지는 지우지 않아 재전달 대상(결국 DLQ)으로 남음."""
    from types import SimpleNamespace

    from app.application.models.messaging import QueueMessage

    acked = []
    queue = SimpleNamespace(receive=lambda n, w: [QueueMessage(receipt="r1", body="not-json", receive_count=1)],
                            ack=acked.append)
    services = SimpleNamespace(queue=queue, finish_notice=harness.services.finish_notice)
    assert consume_once(services, 10, 1) == 0
    assert acked == []


def test_relay_loop_runs_one_cycle_and_stops(harness):
    """중계 반복은 stop 신호가 오면 끝나고 한 주기는 실행함."""
    stop = threading.Event()
    timer = threading.Timer(0.5, stop.set)
    timer.start()
    run_relay_loop(harness.services, 0.1, stop)
    assert stop.is_set()


def test_cleanup_job_runs_both_jobs_without_error(harness):
    """정리 작업 1회 실행이 예외 없이 끝남."""
    run_cleanup_once(harness.services)
