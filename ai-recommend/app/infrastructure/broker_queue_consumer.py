"""SQS 대기열 꺼내기 루프(구독 대기열 · 재계산 대기열 공용, 기술 전용)."""
import json
import logging
import signal
from collections.abc import Callable
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.infrastructure.broker_clients import ClientFactory

logger = logging.getLogger(__name__)

MessageHandler = Callable[[dict[str, Any]], bool]


class BrokerQueueConsumer:
    """메시지 종류(event · job)로 bootstrap이 넣은 처리 함수를 부름.

    처리 함수가 True면 삭제(ack), False · 예외면 그대로 둠 → 보이지 않는 시간 뒤 재전달.
    받은 횟수가 max_deliveries를 넘었거나 JSON이 아니면 실패 대기열로 옮김(NFR-V06).
    """

    def __init__(self, queue_name: str, client_factory: ClientFactory, handlers: dict[str, MessageHandler],
                 max_deliveries: int, wait_seconds: int = 10, batch_size: int = 10) -> None:
        self._queue_url = queue_name
        self._client_factory = client_factory
        self._handlers = handlers
        self._max_deliveries = max_deliveries
        self._wait_seconds = wait_seconds
        self._batch_size = batch_size
        self._stopping = False
        self._dlq_url: str | None = None

    def run_forever(self) -> None:
        """종료 신호(SIGINT · SIGTERM)를 받을 때까지 꺼내기를 반복함."""
        def stop(_signum: int, _frame: object) -> None:
            self._stopping = True

        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
        while not self._stopping:
            try:
                self.poll_once()
            except (BotoCoreError, ClientError) as error:
                logger.warning("대기열 꺼내기 실패: %s", type(error).__name__)

    def poll_once(self) -> int:
        """한 번 꺼내 처리하고 ack한 메시지 수를 반환함."""
        response = self._client_factory("sqs").receive_message(
            QueueUrl=self._queue_url, MaxNumberOfMessages=self._batch_size, WaitTimeSeconds=self._wait_seconds,
            AttributeNames=["ApproximateReceiveCount"], MessageAttributeNames=["All"])
        acked = 0
        for message in response.get("Messages", []):
            if self._dispatch(message):
                self._client_factory("sqs").delete_message(QueueUrl=self._queue_url,
                                                           ReceiptHandle=message["ReceiptHandle"])
                acked += 1
        return acked

    def _dispatch(self, message: dict[str, Any]) -> bool:
        """메시지 하나를 처리함. 반환값: 대기열에서 지워도 되면 True(처리 완료 또는 실패 대기열로 옮김)."""
        receive_count = int(message.get("Attributes", {}).get("ApproximateReceiveCount", "1"))
        try:
            body = json.loads(message["Body"])
        except (json.JSONDecodeError, KeyError):
            self._move_to_dead_letter(message, "JSON이 아님")
            return True
        if not isinstance(body, dict):
            self._move_to_dead_letter(message, "JSON 객체가 아님")
            return True
        if receive_count > self._max_deliveries:
            self._move_to_dead_letter(message, f"최대 전달 {self._max_deliveries}회 초과")
            return True
        kind = "job" if "job_type" in body else "event" if "event_type" in body else None
        handler = self._handlers.get(kind) if kind else None
        if handler is None:
            self._move_to_dead_letter(message, f"처리할 수 없는 메시지 종류: {kind}")
            return True
        try:
            return handler(body)
        except Exception:  # 처리 실패는 재전달로 흡수(멱등 처리), 원인은 로그로 남김
            logger.exception("메시지 처리 실패 kind=%s receive_count=%d", kind, receive_count)
            return False

    def _move_to_dead_letter(self, message: dict[str, Any], reason: str) -> None:
        """대기열 RedrivePolicy의 실패 대기열로 원문을 옮김."""
        sqs = self._client_factory("sqs")
        if self._dlq_url is None:
            attrs = sqs.get_queue_attributes(QueueUrl=self._queue_url, AttributeNames=["RedrivePolicy"])["Attributes"]
            policy = attrs.get("RedrivePolicy")
            if not policy:
                logger.error("실패 대기열 설정 없음, 메시지를 버림 reason=%s", reason)
                return
            dlq_name = json.loads(policy)["deadLetterTargetArn"].rsplit(":", 1)[-1]
            self._dlq_url = sqs.get_queue_url(QueueName=dlq_name)["QueueUrl"]
        sqs.send_message(QueueUrl=self._dlq_url, MessageBody=message.get("Body", ""),
                         MessageAttributes={"failure_reason": {"DataType": "String", "StringValue": reason[:200]}})
        logger.warning("실패 대기열로 이동 reason=%s", reason)
