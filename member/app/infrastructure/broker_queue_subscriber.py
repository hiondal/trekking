"""구독 대기열(SQS) 받기 어댑터."""
from typing import Any

from app.application.models.messaging import QueueMessage
from app.application.ports import QueueSubscriberPort


class BrokerQueueSubscriber(QueueSubscriberPort):
    """QueueSubscriberPort를 SQS 긴 대기 수신 · 삭제로 구현함."""

    def __init__(self, sqs_client: Any, queue_url: str):
        self._sqs = sqs_client
        self._queue_url = queue_url

    def receive(self, max_messages: int, wait_seconds: int) -> list[QueueMessage]:
        """메시지를 받아 반환함. 받은 메시지는 가시성 시간 동안 다른 소비자에게 숨겨짐."""
        response = self._sqs.receive_message(QueueUrl=self._queue_url, MaxNumberOfMessages=max_messages,
                                             WaitTimeSeconds=wait_seconds, AttributeNames=["ApproximateReceiveCount"])
        return [QueueMessage(receipt=m["ReceiptHandle"], body=m["Body"],
                             receive_count=int(m.get("Attributes", {}).get("ApproximateReceiveCount", "1")))
                for m in response.get("Messages", [])]

    def ack(self, receipt: str) -> None:
        """처리를 마친 메시지를 대기열에서 지움."""
        self._sqs.delete_message(QueueUrl=self._queue_url, ReceiptHandle=receipt)
