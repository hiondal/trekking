"""SQS 대기열 어댑터(위치 대기열 · 구독 대기열). 로컬은 moto 주소를 boto3 클라이언트에 주입함."""

import json
import logging
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError
from app.application.ports import LocationQueuePort, SubscriptionQueuePort

logger = logging.getLogger(__name__)

SQS_MAX_BATCH = 10
SQS_MAX_WAIT_SECONDS = 20


def _parse_body(raw: str) -> dict[str, Any]:
    """메시지 본문 JSON 풀기. SNS 봉투(Notification)면 안쪽 Message를 꺼냄. 깨진 본문은 표시만 남겨 처리기가 거름."""
    try:
        body = json.loads(raw)
    except ValueError:
        return {"_unparsable": raw[:200]}
    if isinstance(body, dict) and body.get("Type") == "Notification" and "Message" in body:
        try:
            body = json.loads(body["Message"])
        except ValueError:
            return {"_unparsable": str(body["Message"])[:200]}
    return body if isinstance(body, dict) else {"_unparsable": raw[:200]}


class _SqsReceiver:
    """수신 · 삭제 · 연결 확인 공통 동작."""

    def __init__(self, client: Any, queue_url: str) -> None:
        self._client = client
        self._queue_url = queue_url

    def receive(self, max_messages: int, wait_seconds: int) -> list[tuple[str, dict[str, Any]]]:
        """(수신 표, 본문) 목록. 연결 실패는 일시 불가로 올림(작업자가 쉬었다 다시 시도)."""
        try:
            response = self._client.receive_message(
                QueueUrl=self._queue_url,
                MaxNumberOfMessages=min(max_messages, SQS_MAX_BATCH),
                WaitTimeSeconds=min(wait_seconds, SQS_MAX_WAIT_SECONDS),
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"queue receive failed: {type(exc).__name__}") from exc
        return [(item["ReceiptHandle"], _parse_body(item["Body"])) for item in response.get("Messages", [])]

    def delete(self, receipt_handle: str) -> None:
        """처리한 메시지 삭제."""
        try:
            self._client.delete_message(QueueUrl=self._queue_url, ReceiptHandle=receipt_handle)
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"queue delete failed: {type(exc).__name__}") from exc

    def ping(self) -> bool:
        """대기열 속성을 읽어 연결 확인."""
        try:
            self._client.get_queue_attributes(QueueUrl=self._queue_url, AttributeNames=["QueueArn"])
            return True
        except BotoCoreError, ClientError:
            return False


class SqsLocationQueue(_SqsReceiver, LocationQueuePort):
    """위치 대기열(입구가 넣고 작업자가 꺼냄)."""

    def enqueue(self, body: dict[str, Any]) -> str:
        """메시지 넣기, 메시지 번호 반환."""
        try:
            response = self._client.send_message(
                QueueUrl=self._queue_url, MessageBody=json.dumps(body, ensure_ascii=False, separators=(",", ":"))
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"location queue enqueue failed: {type(exc).__name__}") from exc
        return str(response["MessageId"])


class SqsSubscriptionQueue(_SqsReceiver, SubscriptionQueuePort):
    """구독 대기열(E-2 수신, 주제가 원본 전달로 넣음)."""
