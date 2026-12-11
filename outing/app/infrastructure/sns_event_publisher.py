"""SNS 사건 발행 어댑터(event_type 메시지 속성으로 구독 필터가 동작)."""

import json
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError, OutboxRecord
from app.application.ports import EventPublisherPort


class SnsEventPublisher(EventPublisherPort):
    """사건 봉투를 주제에 발행하고 SNS 접수 번호를 확인함."""

    def __init__(self, client: Any, topic_arn: str) -> None:
        self._client = client
        self._topic_arn = topic_arn

    def publish(self, record: OutboxRecord) -> None:
        """봉투 JSON을 event_type 속성과 함께 발행. 접수 실패는 DependencyUnavailableError."""
        try:
            response = self._client.publish(
                TopicArn=self._topic_arn,
                Message=json.dumps(record.envelope(), ensure_ascii=False, separators=(",", ":")),
                MessageAttributes={"event_type": {"DataType": "String", "StringValue": record.event_type}},
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"event publish failed: {type(exc).__name__}") from exc
        if not response.get("MessageId"):
            raise DependencyUnavailableError("event publish returned no message id")
