"""EventPublisherPort 구현(SNS 사건 주제 발행)."""
import json

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models import AiRecommendError, OutboxRecord
from app.application.ports import EventPublisherPort
from app.infrastructure.broker_clients import ClientFactory


class BrokerEventPublisher(EventPublisherPort):
    """사건을 평평한 JSON(공통 머리 + 본문)으로 발행하고 event_type 메시지 속성을 붙임.

    구독 대기열은 event_type 속성으로 필터하고 원본 전달(raw delivery)로 받음(backing-service-result.md).
    """

    def __init__(self, topic: str, client_factory: ClientFactory) -> None:
        self._topic = topic
        self._client_factory = client_factory

    def publish(self, record: OutboxRecord) -> None:
        """사건 1건 발행. 예외: SNS 실패 · 시간 초과면 AiRecommendError(QUEUE_UNAVAILABLE, 503)."""
        try:
            self._client_factory("sns").publish(
                TopicArn=self._topic,
                Message=json.dumps(record.message_body(), ensure_ascii=False, default=str),
                MessageAttributes={"event_type": {"DataType": "String", "StringValue": record.event_type}},
            )
        except (BotoCoreError, ClientError) as error:
            raise AiRecommendError("QUEUE_UNAVAILABLE", f"사건 발행 실패: {type(error).__name__}", 503) from error
