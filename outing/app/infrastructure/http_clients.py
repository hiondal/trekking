"""S-2(코스 출발 확인) · S-3(회원 알림 대상) 동기 호출 어댑터. 제한 시간 · 차단기 · 재시도 없음."""

import logging
from typing import Any

import httpx

from app.application.models.common import DependencyUnavailableError
from app.application.models.events import DepartureStatus, MemberNotificationProfile
from app.application.ports import CourseClientPort, MemberClientPort
from app.infrastructure.circuit_breaker import CircuitBreaker
from app.infrastructure.service_token import ServiceTokenIssuer

logger = logging.getLogger(__name__)

COURSE_AUDIENCE = "course"
MEMBER_AUDIENCE = "member"


class _InternalHttpCaller:
    """서비스 토큰을 붙여 한 번만 호출하고 실패를 DependencyUnavailableError로 통일함."""

    def __init__(
        self, base_url: str, audience: str, tokens: ServiceTokenIssuer, breaker: CircuitBreaker, client: httpx.Client
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._audience = audience
        self._tokens = tokens
        self._breaker = breaker
        self._client = client

    def get(
        self, path: str, params: dict[str, Any] | None = None, accept_not_found: bool = False
    ) -> dict[str, Any] | None:
        """GET 호출. 404를 허용하면 None. 연결 실패 · 제한 시간 · 5xx · 인증 실패는 차단기에 실패로 기록함."""
        if not self._breaker.allow():
            raise DependencyUnavailableError(f"{self._audience} circuit open")
        try:
            token = self._tokens.issue(self._audience)
            response = self._client.get(
                f"{self._base_url}{path}", params=params, headers={"Authorization": f"Bearer {token}"}
            )
        except DependencyUnavailableError:
            raise
        except httpx.HTTPError as exc:
            self._breaker.record_failure()
            raise DependencyUnavailableError(f"{self._audience} call failed: {type(exc).__name__}") from exc
        if response.status_code == 404 and accept_not_found:
            self._breaker.record_success()
            return None
        if response.status_code >= 400:
            self._breaker.record_failure()
            raise DependencyUnavailableError(f"{self._audience} returned {response.status_code}")
        try:
            body = response.json()
        except ValueError as exc:
            self._breaker.record_failure()
            raise DependencyUnavailableError(f"{self._audience} returned invalid JSON") from exc
        self._breaker.record_success()
        if not isinstance(body, dict):
            raise DependencyUnavailableError(f"{self._audience} returned a non-object body")
        return body


class HttpCourseClient(CourseClientPort):
    """코스 서비스 GET /internal/courses/{course_id}/departure-check."""

    def __init__(
        self, base_url: str, tokens: ServiceTokenIssuer, breaker: CircuitBreaker, client: httpx.Client
    ) -> None:
        self._caller = _InternalHttpCaller(base_url, COURSE_AUDIENCE, tokens, breaker, client)

    def check_departure(self, course_id: str, bundle_version: int) -> DepartureStatus:
        """출발 가능 여부. 없는 코스(404)는 출발 불가로 돌려줌."""
        body = self._caller.get(
            f"/internal/courses/{course_id}/departure-check", {"bundle_version": bundle_version}, True
        )
        if body is None:
            return DepartureStatus(False, "COURSE_NOT_FOUND", bundle_version, False, None)
        try:
            return DepartureStatus(
                allowed=bool(body["departure_allowed"]),
                block_reason=body.get("block_reason"),
                current_bundle_version=int(body["current_bundle_version"]),
                weather_warning=bool(body["has_severe_warning"]),
                course_name=body.get("course_name"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DependencyUnavailableError("course response shape mismatch") from exc


class HttpMemberClient(MemberClientPort):
    """회원 서비스 GET /internal/couples/{couple_id}/notification-targets."""

    def __init__(
        self, base_url: str, tokens: ServiceTokenIssuer, breaker: CircuitBreaker, client: httpx.Client
    ) -> None:
        self._caller = _InternalHttpCaller(base_url, MEMBER_AUDIENCE, tokens, breaker, client)

    def get_notification_profile(self, couple_id: str) -> MemberNotificationProfile:
        """부부 두 분 기기 알림 주소 · 자녀 공개 설정 · 가명 번호."""
        body = self._caller.get(f"/internal/couples/{couple_id}/notification-targets")
        if body is None:
            raise DependencyUnavailableError("member returned no body")
        tokens: dict[str, list[str]] = {}
        settings: dict[str, dict[str, list[str]]] = {}
        try:
            for member in body["members"]:
                person_id = str(member["person_id"])
                tokens[person_id] = [str(device["push_token"]) for device in member.get("devices", [])]
                settings[person_id] = {
                    str(grant["child_id"]): [str(item) for item in grant.get("enabled_items", [])]
                    for grant in member.get("child_visibility", [])
                }
            return MemberNotificationProfile(str(body["pseudonym_id"]), tokens, settings)
        except (KeyError, TypeError, ValueError) as exc:
            raise DependencyUnavailableError("member response shape mismatch") from exc
