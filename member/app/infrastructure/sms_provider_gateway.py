"""문자 발송 어댑터: 네이버클라우드 SENS HTTP 구현(서명 · 재시도 · 차단기)과 가짜 발송 구현(파일 기록)."""
import base64
import hashlib
import hmac
import json
import logging
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
from tenacity import RetryError, retry, retry_if_exception_type, stop_after_attempt, wait_fixed

from app.application.models.messaging import SmsSendResult
from app.application.ports import SmsGatewayPort

logger = logging.getLogger(__name__)

_SMS_MAX_BYTES = 90  # 단문(SMS) 한도. 넘으면 장문(LMS)으로 보냄(EUC-KR 기준 바이트)


class SensSendError(Exception):
    """SENS 호출 실패(네트워크 오류 · 5xx · 응답 코드 이상). 재시도 대상임."""


class SmsProviderGateway(SmsGatewayPort):
    """SmsGatewayPort를 SENS(SMS v2)로 구현함.

    크리덴셜이 없으면 만들 수 없음(bootstrap이 설정으로 선택). 재시도와 차단기는 이 안에서 처리하고 실패는 결과로 반환함.
    """

    def __init__(self, base_url: str, service_id: str, access_key: str, secret_key: str, sender_number: str,
                 lms_subject: str, timeout_seconds: float, retry_attempts: int, breaker_failure_threshold: int,
                 breaker_open_seconds: int, client: httpx.Client | None = None):
        self._base_url = base_url.rstrip("/")
        self._uri = f"/sms/v2/services/{service_id}/messages"
        self._access_key, self._secret_key = access_key, secret_key
        self._sender, self._lms_subject = sender_number, lms_subject
        self._attempts = max(1, retry_attempts)
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._threshold, self._open_seconds = breaker_failure_threshold, breaker_open_seconds
        self._failures = 0
        self._open_until = 0.0
        self._lock = threading.Lock()

    def _signature(self, timestamp: str) -> str:
        """SENS 서명 v2: HMAC-SHA256(secret, 'POST {uri}\\n{timestamp}\\n{accessKey}')을 base64로 만듦."""
        message = f"POST {self._uri}\n{timestamp}\n{self._access_key}".encode()
        return base64.b64encode(hmac.new(self._secret_key.encode(), message, hashlib.sha256).digest()).decode()

    def _body(self, to_phone: str, text: str) -> dict:
        is_long = len(text.encode("euc-kr", errors="replace")) > _SMS_MAX_BYTES
        body = {"type": "LMS" if is_long else "SMS", "contentType": "COMM", "countryCode": "82",
                "from": self._sender, "content": text, "messages": [{"to": to_phone}]}
        if is_long:
            body["subject"] = self._lms_subject
        return body

    def _post_once(self, to_phone: str, text: str) -> None:
        timestamp = str(int(time.time() * 1000))
        headers = {"Content-Type": "application/json; charset=utf-8", "x-ncp-apigw-timestamp": timestamp,
                   "x-ncp-iam-access-key": self._access_key, "x-ncp-apigw-signature-v2": self._signature(timestamp)}
        try:
            response = self._client.post(self._base_url + self._uri, headers=headers,
                                         content=json.dumps(self._body(to_phone, text), ensure_ascii=False).encode())
        except httpx.HTTPError as error:
            raise SensSendError(f"연결 오류: {type(error).__name__}") from error
        if response.status_code != 202:
            raise SensSendError(f"SENS 응답 {response.status_code}")

    def send(self, to_phone: str, text: str) -> SmsSendResult:
        """차단기가 열려 있으면 바깥 호출 없이 실패를 반환하고, 아니면 재시도 포함 발송을 시도함. 번호 · 문구는 로그에 남기지 않음."""
        with self._lock:
            if time.monotonic() < self._open_until:
                return SmsSendResult(success=False, failure_reason="BREAKER_OPEN")
        attempt = retry(stop=stop_after_attempt(self._attempts), wait=wait_fixed(0.2),
                        retry=retry_if_exception_type(SensSendError), reraise=False)(self._post_once)
        try:
            attempt(to_phone, text)
        except RetryError as error:
            reason = str(error.last_attempt.exception())
            with self._lock:
                self._failures += 1
                if self._failures >= self._threshold:
                    self._open_until = time.monotonic() + self._open_seconds
                    self._failures = 0
                    logger.warning("문자 발송 차단기를 엶(%s초)", self._open_seconds)
            return SmsSendResult(success=False, failure_reason=reason[:200])
        with self._lock:
            self._failures = 0
        return SmsSendResult(success=True)


class FakeSmsGateway(SmsGatewayPort):
    """SmsGatewayPort의 로컬 대체 구현. 실제 발송 없이 보낸 문자를 줄 단위 JSON 파일에 적어 개발자가 읽게 함.

    SMS_MODE=fake에서만 쓰며, 파일에는 확인번호가 평문으로 남으므로 운영에서는 사용하지 않음.
    """

    def __init__(self, outbox_file: str):
        self._path = Path(outbox_file)
        self._lock = threading.Lock()

    def send(self, to_phone: str, text: str) -> SmsSendResult:
        """문자를 파일 끝에 한 줄로 추가하고 성공을 반환함. 파일을 쓸 수 없으면 실패 결과를 반환함."""
        line = json.dumps({"sent_at": datetime.now(UTC).isoformat(), "to": to_phone, "text": text},
                          ensure_ascii=False)
        try:
            with self._lock:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
        except OSError as error:
            return SmsSendResult(success=False, failure_reason=f"LOCAL_FILE_ERROR: {type(error).__name__}")
        return SmsSendResult(success=True)
