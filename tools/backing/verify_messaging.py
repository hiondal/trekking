"""Q-1 시험: moto에서 SNS -> SQS 원본 전달(RawMessageDelivery)과 event_type 메시지 속성 필터가 동작하는지 확인.

사용: python tools/backing/verify_messaging.py  (moto가 떠 있고 bootstrap_messaging.py가 실행된 상태)
종료 코드 0 = 모두 통과, 1 = 실패 있음. 시험 메시지는 시험 뒤 대기열에서 모두 소비해 비운다.
"""
import json
import os
import sys
import time
import uuid

import boto3

ENDPOINT = os.environ.get("AWS_ENDPOINT_URL", "http://localhost:5000")
REGION = os.environ.get("AWS_REGION", "ap-northeast-2")
kw = dict(endpoint_url=ENDPOINT, region_name=REGION, aws_access_key_id="test", aws_secret_access_key="test")
sns, sqs = boto3.client("sns", **kw), boto3.client("sqs", **kw)

# 발행할 사건 종류 -> 받아야 하는 대기열 (bootstrap_messaging.SUBSCRIPTIONS와 같은 기대값)
EXPECT = {
    "CoupleProfileChanged": {"ai-sub"},
    "CoupleConsentWithdrawn": {"ai-sub", "course-sub", "outing-sub"},
    "OutingFinished": {"ai-sub", "member-sub"},
    "RecommendationComputed": {"course-sub"},
    "ReasonSentencePublished": {"course-sub"},
}
QUEUES = ["member-sub", "course-sub", "outing-sub", "ai-sub"]


def drain(queue_url, wait=1.0):
    msgs, deadline = [], time.time() + wait
    while time.time() < deadline:
        resp = sqs.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10,
                                   MessageAttributeNames=["All"], WaitTimeSeconds=1)
        for m in resp.get("Messages", []):
            msgs.append(m)
            sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=m["ReceiptHandle"])
    return msgs


def main():
    topic_arn = sns.create_topic(Name="trekking-events")["TopicArn"]
    urls = {q: sqs.get_queue_url(QueueName=q)["QueueUrl"] for q in QUEUES}
    for u in urls.values():
        drain(u, 0.5)  # 이전 잔여 제거

    sent = {}
    for event_type in EXPECT:
        envelope = {"event_id": str(uuid.uuid4()), "event_type": event_type, "version": 1, "payload": {"k": "v"}}
        sent[event_type] = envelope
        sns.publish(TopicArn=topic_arn, Message=json.dumps(envelope, ensure_ascii=False),
                    MessageAttributes={"event_type": {"DataType": "String", "StringValue": event_type},
                                       "traceparent": {"DataType": "String", "StringValue": "00-test-01"}})

    failures = []
    for q in QUEUES:
        got = drain(urls[q])
        got_types = set()
        for m in got:
            try:
                body = json.loads(m["Body"])
            except ValueError:
                failures.append(f"{q}: 본문이 JSON이 아님(원본 전달 아님?) {m['Body'][:80]}")
                continue
            if "Type" in body and "TopicArn" in body:
                failures.append(f"{q}: SNS 봉투 그대로 수신(RawMessageDelivery 미적용)")
                continue
            got_types.add(body["event_type"])
            if body != sent[body["event_type"]]:
                failures.append(f"{q}: 본문이 발행 원본과 다름")
            attrs = m.get("MessageAttributes", {})
            if "event_type" in attrs:
                print(f"  note {q} {body['event_type']}: 수신 메시지 속성 event_type/traceparent 보존 = "
                      f"{'traceparent' in attrs}")
        expected = {t for t, qs in EXPECT.items() if q in qs}
        status = "OK " if got_types == expected else "FAIL"
        print(f"{status} {q}: 받음 {sorted(got_types)} / 기대 {sorted(expected)}")
        if got_types != expected:
            failures.append(f"{q}: 받음 {sorted(got_types)} != 기대 {sorted(expected)}")

    print("RESULT:", "PASS" if not failures else "FAIL")
    for f in failures:
        print(" -", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
