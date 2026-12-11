"""구독 대기열 어댑터(SQS)."""

from __future__ import annotations

from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError
from app.application.ports import MessageSourcePort


class SqsMessageSource(MessageSourcePort):
    """MessageSourcePort를 SQS 대기열로 구현함."""

    def __init__(self, sqs: Any, queue_url: str):
        self._sqs, self._queue_url = sqs, queue_url

    def receive(self, max_messages: int, wait_seconds: int) -> list[tuple[str, str]]:
        """(받은 영수증, 본문) 목록을 받음. 없으면 빈 목록. 예외: 대기열 오류면 DependencyUnavailableError."""
        try:
            response = self._sqs.receive_message(
                QueueUrl=self._queue_url, MaxNumberOfMessages=max_messages, WaitTimeSeconds=wait_seconds
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError("구독 대기열 받기 실패") from exc
        return [(m["ReceiptHandle"], m["Body"]) for m in response.get("Messages", [])]

    def ack(self, receipt: str) -> None:
        """처리 끝난 메시지를 지움. 예외: 대기열 오류면 DependencyUnavailableError."""
        try:
            self._sqs.delete_message(QueueUrl=self._queue_url, ReceiptHandle=receipt)
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError("구독 대기열 확인 처리 실패") from exc

    def is_reachable(self) -> bool:
        """대기열에 연결할 수 있는지 확인함."""
        try:
            self._sqs.get_queue_attributes(QueueUrl=self._queue_url, AttributeNames=["QueueArn"])
        except BotoCoreError, ClientError:
            return False
        return True
