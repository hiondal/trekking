"""사건 발행 어댑터(SNS). 본문은 JSON, 사건 종류는 event_type 메시지 속성으로 보내 구독 필터가 가름."""

from __future__ import annotations

import json
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError
from app.application.ports import EventPublisherPort

EVENT_TYPE_ATTRIBUTE = "event_type"  # 구독 필터 속성 이름(moto-init 구독 필터와 같음)


class SnsEventPublisher(EventPublisherPort):
    """EventPublisherPort를 SNS 주제로 구현함."""

    def __init__(self, sns: Any, topic_arn: str):
        self._sns, self._topic_arn = sns, topic_arn

    def publish(self, event_type: str, body: dict[str, Any]) -> None:
        """사건 본문을 event_type 메시지 속성과 함께 발행함. 예외: 실패면 DependencyUnavailableError."""
        try:
            self._sns.publish(
                TopicArn=self._topic_arn,
                Message=json.dumps(body, ensure_ascii=False),
                MessageAttributes={EVENT_TYPE_ATTRIBUTE: {"DataType": "String", "StringValue": event_type}},
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"사건 발행 실패({event_type})") from exc
