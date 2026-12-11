"""공공데이터포털(data.go.kr) 호출 공통 부품: 인증키 가림 · 응답 형식 해석 · 오류 변환(ACL)."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import unquote

import httpx

from app.application.models.common import DependencyUnavailableError
from app.infrastructure.resilience import CircuitBreaker

SUCCESS_CODES = {"00", "0", "0000", "INFO-000"}  # 공공데이터포털 정상 결과 코드(API별 표기가 다름)
_ERROR_TEXT = re.compile(r"<(?:errMsg|resultMsg)>([^<]+)</(?:errMsg|resultMsg)>")


class PublicDataClient:
    """공공데이터포털 GET 호출. 인증키는 요청에만 싣고 오류 · 로그 메시지에는 절대 넣지 않음."""

    def __init__(self, service_key: str, breaker: CircuitBreaker, client: httpx.Client | None = None):
        self._key, self._breaker = unquote(service_key), breaker  # 포털이 주는 '인코딩 키'도 받도록 풀어서 보관
        self._client = client or httpx.Client()

    def get(self, url: str, params: dict[str, Any], timeout_seconds: float) -> dict[str, Any]:
        """GET 호출 후 응답 본문(body 객체 또는 전체 객체)을 돌려줌.

        예외: 키 없음 · 제한 시간 · 연결 실패 · HTTP 오류 · 포털 오류 코드 · 해석 불가면 DependencyUnavailableError
        (메시지에는 오류 코드만 있고 인증키 · 주소는 없음). 연속 실패가 쌓이면 차단기가 열림.
        """
        if not self._key:
            raise DependencyUnavailableError("공공데이터 인증키가 설정되지 않음")
        return self._breaker.call(lambda: self._request(url, params, timeout_seconds))

    def _request(self, url: str, params: dict[str, Any], timeout_seconds: float) -> dict[str, Any]:
        try:
            response = self._client.get(url, params={**params, "serviceKey": self._key}, timeout=timeout_seconds)
        except httpx.TimeoutException as exc:
            raise DependencyUnavailableError("공공데이터 응답 시간 초과") from exc
        except httpx.HTTPError as exc:  # 예외 문자열에 인증키가 담긴 주소가 있어 종류만 남김
            raise DependencyUnavailableError(f"공공데이터 연결 실패({type(exc).__name__})") from None
        if response.status_code >= 400:
            try:
                self._unwrap(response.text)  # 인증 오류 등은 4xx와 함께 본문에 오류 코드가 담겨 옴
            except DependencyUnavailableError as exc:
                raise DependencyUnavailableError(f"{exc} HTTP {response.status_code}") from None
            raise DependencyUnavailableError(f"공공데이터 HTTP {response.status_code}")
        return self._unwrap(response.text)

    @staticmethod
    def _unwrap(text: str) -> dict[str, Any]:
        try:
            data = json.loads(text)
        except ValueError:
            found = _ERROR_TEXT.search(text)
            raise DependencyUnavailableError(
                f"공공데이터 오류({found.group(1) if found else '해석 불가 응답'})"
            ) from None
        if "OpenAPI_ServiceResponse" in data:  # 인증 오류 등 게이트웨이가 돌려주는 형식
            head = data["OpenAPI_ServiceResponse"].get("cmmMsgHeader", {})
            raise DependencyUnavailableError(
                f"공공데이터 오류(코드 {head.get('returnReasonCode')}, {head.get('errMsg')})"
            )
        response = data.get("response", data)
        header = response.get("header", {})
        code = str(header.get("resultCode", "00"))
        if code not in SUCCESS_CODES:
            raise DependencyUnavailableError(f"공공데이터 오류(코드 {code}, {header.get('resultMsg')})")
        body = response.get("body", response)
        return body if isinstance(body, dict) else {}


def items_of(body: dict[str, Any]) -> list[dict[str, Any]]:
    """응답 body 안 items.item을 목록으로 돌려줌(항목이 1개면 객체 · 없으면 빈 문자열인 포털 관례를 흡수함)."""
    items = body.get("items")
    if not isinstance(items, dict):
        return items if isinstance(items, list) else []
    item = items.get("item", [])
    if isinstance(item, dict):
        return [item]
    return item if isinstance(item, list) else []
