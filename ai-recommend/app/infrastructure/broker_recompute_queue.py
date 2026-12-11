"""RecomputeQueuePort 구현(SQS 재계산 대기열 ai-recompute)."""
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models import AiRecommendError, QueueMetrics, RecomputeJob, RecomputeJobType
from app.application.ports import RecomputeQueuePort
from app.domain.entities import SentenceKey
from app.domain.enums import Season, WeatherBand
from app.infrastructure.broker_clients import ClientFactory


def job_to_body(job: RecomputeJob) -> dict[str, Any]:
    """작업을 대기열 본문(JSON)으로 바꿈. job_type 칸으로 사건 메시지와 구분함."""
    body: dict[str, Any] = {"job_type": job.job_type.value, "pseudonym_id": job.pseudonym_id,
                            "region_code": job.region_code, "sentence_key": None}
    if job.sentence_key is not None:
        key = job.sentence_key
        body["sentence_key"] = {"course_id": key.course_id, "weather_band": key.weather_band.value,
                                "stage": key.stage, "season": key.season.value}
    return body


def sentence_key_from_body(raw: dict[str, Any]) -> SentenceKey:
    """대기열 본문의 sentence_key를 도메인 키로 바꿈."""
    return SentenceKey(course_id=str(raw["course_id"]), weather_band=WeatherBand(raw["weather_band"]),
                       stage=int(raw["stage"]), season=Season(raw["season"]))


def job_from_body(body: dict[str, Any]) -> RecomputeJob:
    """대기열 본문을 작업으로 바꿈(job_to_body의 반대). 예외: 칸 · 값이 틀리면 KeyError · ValueError."""
    raw_key = body.get("sentence_key")
    return RecomputeJob(job_type=RecomputeJobType(body["job_type"]), pseudonym_id=body.get("pseudonym_id"),
                        region_code=body.get("region_code"),
                        sentence_key=sentence_key_from_body(raw_key) if raw_key else None)


class BrokerRecomputeQueue(RecomputeQueuePort):
    """재계산 작업 보내기 · 상태 보기. 실패 대기열 이름은 대기열의 RedrivePolicy에서 찾음."""

    def __init__(self, queue_name: str, client_factory: ClientFactory) -> None:
        self._queue_url = queue_name  # SQS는 이름 대신 주소(RECOMPUTE_QUEUE_URL)로 다룸
        self._client_factory = client_factory

    def enqueue(self, job: RecomputeJob) -> None:
        """작업 1건 보내기. 예외: 실패면 AiRecommendError(QUEUE_UNAVAILABLE, 503)."""
        try:
            self._client_factory("sqs").send_message(QueueUrl=self._queue_url,
                                                      MessageBody=json.dumps(job_to_body(job), ensure_ascii=False))
        except (BotoCoreError, ClientError) as error:
            raise AiRecommendError("QUEUE_UNAVAILABLE", "재계산 대기열에 넣을 수 없음", 503) from error

    def ping(self) -> bool:
        """대기열 속성을 읽어 연결 확인."""
        try:
            self._client_factory("sqs").get_queue_attributes(QueueUrl=self._queue_url, AttributeNames=["QueueArn"])
            return True
        except (BotoCoreError, ClientError):
            return False

    def get_metrics(self) -> QueueMetrics:
        """대기 건수(SQS 속성) · 가장 오래된 나이(CloudWatch, 자료 없으면 0) · 실패 대기열 건수."""
        try:
            sqs = self._client_factory("sqs")
            attrs = sqs.get_queue_attributes(
                QueueUrl=self._queue_url,
                AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible",
                                "RedrivePolicy", "QueueArn"])["Attributes"]
            pending = int(attrs.get("ApproximateNumberOfMessages", 0)) + int(
                attrs.get("ApproximateNumberOfMessagesNotVisible", 0))
            dead_letter = self._dead_letter_count(sqs, attrs.get("RedrivePolicy"))
            oldest = self._oldest_age(attrs.get("QueueArn", ""))
        except (BotoCoreError, ClientError) as error:
            raise AiRecommendError("QUEUE_UNAVAILABLE", "재계산 대기열 상태를 읽을 수 없음", 503) from error
        return QueueMetrics(pending_job_count=pending, oldest_job_age_seconds=oldest, dead_letter_count=dead_letter)

    @staticmethod
    def _dead_letter_count(sqs: Any, redrive_policy: str | None) -> int | None:
        if not redrive_policy:
            return None
        dlq_name = json.loads(redrive_policy)["deadLetterTargetArn"].rsplit(":", 1)[-1]
        dlq_url = sqs.get_queue_url(QueueName=dlq_name)["QueueUrl"]
        attrs = sqs.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["ApproximateNumberOfMessages"])
        return int(attrs["Attributes"].get("ApproximateNumberOfMessages", 0))

    def _oldest_age(self, queue_arn: str) -> int:
        """SQS는 가장 오래된 메시지 나이를 속성으로 주지 않아 CloudWatch 지표 최근 5분 최댓값을 읽음."""
        queue_name = queue_arn.rsplit(":", 1)[-1]
        now = datetime.now(UTC)
        result = self._client_factory("cloudwatch").get_metric_statistics(
            Namespace="AWS/SQS", MetricName="ApproximateAgeOfOldestMessage",
            Dimensions=[{"Name": "QueueName", "Value": queue_name}], StartTime=now - timedelta(minutes=5),
            EndTime=now, Period=60, Statistics=["Maximum"])
        points = result.get("Datapoints", [])
        return int(max(point["Maximum"] for point in points)) if points else 0
