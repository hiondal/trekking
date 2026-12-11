"""사건 주제(SNS) 발행 어댑터."""
import json
from typing import Any

from app.application.ports import EventPublisherPort


class BrokerEventPublisher(EventPublisherPort):
    """EventPublisherPort를 SNS Publish로 구현함. event_type을 메시지 속성에 넣어 구독 필터가 동작하게 함."""

    def __init__(self, sns_client: Any, topic_arn: str):
        self._sns = sns_client
        self._topic_arn = topic_arn

    def publish(self, event_type: str, body: dict[str, Any]) -> None:
        """사건 봉투를 주제에 발행함. 전송이 확정되지 않으면 boto 예외가 그대로 올라감(아웃박스가 다시 시도)."""
        self._sns.publish(TopicArn=self._topic_arn, Message=json.dumps(body, ensure_ascii=False),
                          MessageAttributes={"event_type": {"DataType": "String", "StringValue": event_type}})
