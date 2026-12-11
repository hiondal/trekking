"""moto 서버에 로컬 메시지 자원을 만든다(여러 번 실행해도 결과 같음).

만드는 것: SNS 주제 1, SQS 대기열 6 + DLQ 6, 구독(원본 전달 + event_type 필터), S3 버킷 3(사진 · 코스 묶음 · AI RAG 색인).
moto는 메모리 저장이라 재기동하면 사라지므로 기동 뒤 매번 실행한다(compose의 moto-init이 자동 실행).
"""
import json
import os
import sys

import boto3
from botocore.exceptions import ClientError

ENDPOINT = os.environ.get("AWS_ENDPOINT_URL", "http://localhost:5000")
REGION = os.environ.get("AWS_REGION", "ap-northeast-2")
TOPIC = os.environ.get("EVENT_TOPIC_NAME", "trekking-events")
# AI RAG 색인 버킷 이름은 ai-recommend 설정 RAG_INDEX_BUCKET과 같은 값(기본 trekking-rag-index)
RAG_INDEX_BUCKET = os.environ.get("RAG_INDEX_BUCKET", "trekking-rag-index")
BUCKETS = ["trekking-photo", "trekking-bundle", RAG_INDEX_BUCKET]
MAX_RECEIVE = 5          # 최대 수신 횟수(HLA 8.3.1 시작값 가정)
DAY = 24 * 3600

# 대기열 이름 -> (보존 일수, DLQ 보존 일수). HLA 8.3.1 가정값
QUEUES = {
    "member-sub": (4, 14),
    "course-sub": (4, 14),
    "outing-sub": (4, 14),
    "ai-sub": (4, 14),
    "location-queue": (1, 4),
    "ai-recompute": (4, 14),
}

# 주제 구독: 대기열 -> 받을 사건 종류(logical-architecture.md E-1 ~ E-9)
# location-queue(클라이언트 직접 적재) · ai-recompute(AI 내부 재계산)는 주제를 구독하지 않는다.
SUBSCRIPTIONS = {
    "member-sub": ["OutingFinished"],
    "course-sub": ["CoupleConsentWithdrawn", "CourseLiked", "RecommendationComputed",
                   "RecommendationDeleted", "ReasonSentencePublished"],
    "outing-sub": ["CoupleConsentWithdrawn"],
    "ai-sub": ["CoupleProfileChanged", "CoupleConsentWithdrawn", "CourseCandidatesPublished",
               "WeatherBandChanged", "OutingFinished", "CourseLiked"],
}


def client(service):
    return boto3.client(
        service, endpoint_url=ENDPOINT, region_name=REGION,
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "test"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "test"),
    )


def ensure_queue(sqs, name, retention_days, dlq_arn=None):
    attrs = {"MessageRetentionPeriod": str(retention_days * DAY), "VisibilityTimeout": "60"}
    if dlq_arn:
        attrs["RedrivePolicy"] = json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": MAX_RECEIVE})
    try:
        url = sqs.create_queue(QueueName=name, Attributes=attrs)["QueueUrl"]
    except ClientError as e:
        # 같은 이름이 다른 속성으로 이미 있으면(시험이 속성을 바꾼 경우 등) 속성만 맞춰 다시 실행해도 결과가 같게 함
        if e.response["Error"]["Code"] not in ("QueueAlreadyExists", "QueueNameExists"):
            raise
        url = sqs.get_queue_url(QueueName=name)["QueueUrl"]
        sqs.set_queue_attributes(QueueUrl=url, Attributes=attrs)
    arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    return url, arn


def ensure_subscription(sns, topic_arn, queue_arn, event_types):
    existing = sns.list_subscriptions_by_topic(TopicArn=topic_arn)["Subscriptions"]
    sub_arn = next((s["SubscriptionArn"] for s in existing if s["Endpoint"] == queue_arn), None)
    if sub_arn is None:
        sub_arn = sns.subscribe(TopicArn=topic_arn, Protocol="sqs", Endpoint=queue_arn,
                                ReturnSubscriptionArn=True)["SubscriptionArn"]
    sns.set_subscription_attributes(SubscriptionArn=sub_arn, AttributeName="RawMessageDelivery",
                                    AttributeValue="true")
    sns.set_subscription_attributes(SubscriptionArn=sub_arn, AttributeName="FilterPolicy",
                                    AttributeValue=json.dumps({"event_type": event_types}))
    sns.set_subscription_attributes(SubscriptionArn=sub_arn, AttributeName="FilterPolicyScope",
                                    AttributeValue="MessageAttributes")


def main():
    sns, sqs, s3 = client("sns"), client("sqs"), client("s3")
    topic_arn = sns.create_topic(Name=TOPIC)["TopicArn"]
    print(f"topic  {topic_arn}")

    for name, (days, dlq_days) in QUEUES.items():
        _, dlq_arn = ensure_queue(sqs, f"{name}-dlq", dlq_days)
        url, arn = ensure_queue(sqs, name, days, dlq_arn)
        print(f"queue  {name} (+dlq) {url}")
        if name in SUBSCRIPTIONS:
            ensure_subscription(sns, topic_arn, arn, SUBSCRIPTIONS[name])
            print(f"  sub  {name} <- {SUBSCRIPTIONS[name]}")

    for bucket in BUCKETS:
        try:
            s3.create_bucket(Bucket=bucket,
                             CreateBucketConfiguration={"LocationConstraint": REGION})
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise
        print(f"bucket {bucket}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
