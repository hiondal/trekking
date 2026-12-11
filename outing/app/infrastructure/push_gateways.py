"""푸시 전달 어댑터: FCM HTTP v1(실제 전송) · 화면 알림 피드(웹 대체, G-2)."""

import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx
import jwt

from app.application.models.common import DependencyUnavailableError
from app.application.ports import PushPort
from app.domain.walk.entities import PushMessage
from app.infrastructure.circuit_breaker import CircuitBreaker

logger = logging.getLogger(__name__)

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
FCM_TOKEN_PREFIX = "fcm:"
TOKEN_REFRESH_MARGIN_SECONDS = 60
ASSERTION_TTL_SECONDS = 3600


class WebFeedPushGateway(PushPort):
    """PUSH_MODE=web_feed. 휴대폰이 알림 조회 창구(listOutingNotifications)로 가져가므로 전달 작업 자체가 곧 알림 행임.

    따로 보낼 바깥 시스템이 없어 보냄 표시만 하면 되며, 받음 시각은 recordNotificationReceipt로 기록됨.
    """

    def send(self, message: PushMessage) -> None:
        """알림 행이 이미 조회 창구에 보임. 아무것도 더 보내지 않고 성공으로 돌아감."""
        logger.debug("web feed notification ready notification_id=%s", message.notification_id)


class FcmPushGateway(PushPort):
    """FCM HTTP v1 전송. 서비스 계정 JSON으로 OAuth 접근 토큰을 받아 기기 주소마다 보냄."""

    def __init__(
        self,
        credentials_path: str,
        base_url: str,
        client: httpx.Client,
        breaker: CircuitBreaker,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._credentials_path = credentials_path
        self._base_url = base_url.rstrip("/")
        self._client = client
        self._breaker = breaker
        self._clock = clock
        self._lock = threading.Lock()
        self._account: dict[str, str] | None = None
        self._access_token = ""
        self._access_expires_at = 0.0

    def send(self, message: PushMessage) -> None:
        """기기 주소 중 하나라도 접수되면 성공. 주소가 없거나 모두 실패하면 DependencyUnavailableError."""
        if not message.device_tokens:
            raise DependencyUnavailableError("no device token for push")
        if not self._breaker.allow():
            raise DependencyUnavailableError("fcm circuit open")
        accepted = 0
        last_error = ""
        for token in message.device_tokens:
            try:
                self._send_one(token, message)
                accepted += 1
            except DependencyUnavailableError as exc:
                last_error = str(exc)
        if accepted == 0:
            self._breaker.record_failure()
            raise DependencyUnavailableError(last_error or "fcm send failed")
        self._breaker.record_success()

    def _send_one(self, device_token: str, message: PushMessage) -> None:
        """기기 하나에 보냄. 접수(2xx)가 아니면 일시 불가."""
        account = self._load_account()
        url = f"{self._base_url}/v1/projects/{account['project_id']}/messages:send"
        try:
            response = self._client.post(
                url, json=self._body(device_token, message), headers={"Authorization": f"Bearer {self._token()}"}
            )
        except httpx.HTTPError as exc:
            raise DependencyUnavailableError(f"fcm call failed: {type(exc).__name__}") from exc
        if response.status_code >= 300:
            raise DependencyUnavailableError(f"fcm returned {response.status_code}")

    @staticmethod
    def _body(device_token: str, message: PushMessage) -> dict[str, Any]:
        """FCM v1 본문. 조용한 알림은 data만, 일반 알림은 높은 중요도로 문구를 실음."""
        token = device_token.removeprefix(FCM_TOKEN_PREFIX)
        data = {
            "notification_id": message.notification_id,
            "outing_id": message.outing_id,
            "notification_type": message.notification_type.value,
            **{str(k): v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for k, v in message.data.items()},
        }
        body: dict[str, Any] = {"token": token, "data": data, "android": {"priority": "HIGH"}}
        if not message.silent:
            body["notification"] = {"body": message.message}
        return {"message": body}

    def _load_account(self) -> dict[str, str]:
        """서비스 계정 JSON(경로는 환경변수). 파일이 없거나 깨졌으면 일시 불가."""
        if self._account is None:
            try:
                with open(self._credentials_path, encoding="utf-8") as handle:
                    account = json.load(handle)
                self._account = {
                    key: str(account[key]) for key in ("client_email", "private_key", "project_id", "token_uri")
                }
            except (OSError, ValueError, KeyError) as exc:
                raise DependencyUnavailableError("fcm credentials unavailable") from exc
        return self._account

    def _token(self) -> str:
        """OAuth 접근 토큰(만료 전까지 재사용)."""
        with self._lock:
            now = self._clock()
            if self._access_token and now < self._access_expires_at - TOKEN_REFRESH_MARGIN_SECONDS:
                return self._access_token
            account = self._load_account()
            assertion = jwt.encode(
                {
                    "iss": account["client_email"],
                    "scope": FCM_SCOPE,
                    "aud": account["token_uri"],
                    "iat": int(now),
                    "exp": int(now) + ASSERTION_TTL_SECONDS,
                },
                account["private_key"],
                algorithm="RS256",
            )
            try:
                response = self._client.post(
                    account["token_uri"],
                    data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
                )
                response.raise_for_status()
                payload = response.json()
                self._access_token = str(payload["access_token"])
                self._access_expires_at = now + int(payload.get("expires_in", ASSERTION_TTL_SECONDS))
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                raise DependencyUnavailableError("fcm token exchange failed") from exc
            return self._access_token
