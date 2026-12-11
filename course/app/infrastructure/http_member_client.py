"""회원 서비스 S-1(걷기 조건 조회) HTTP 어댑터. 서비스 토큰(ES256)으로 인증하고 차단기를 거침."""

from __future__ import annotations

import time

import httpx
import jwt

from app.application.models.common import DependencyUnavailableError
from app.application.ports import MemberClientPort
from app.domain.entities import WalkingCondition
from app.domain.enums import FitnessLevel
from app.infrastructure.resilience import CircuitBreaker

SERVICE_NAME = "course-service"  # 서비스 토큰 sub(부르는 서비스, 로컬 인증 규약: {서비스}-service)
MEMBER_AUDIENCE = "member"  # 서비스 토큰 aud(받는 서비스, 회원 yaml 규약)
WALKING_CONDITION_PATH = "/internal/couples/{couple_id}/walking-conditions"


class HttpMemberClient(MemberClientPort):
    """MemberClientPort를 회원 서비스 내부 API로 구현함. 응답에서 이름 · 전화번호는 다루지 않음(응답에 없음)."""

    def __init__(
        self,
        base_url: str,
        signing_key: str,
        algorithm: str,
        token_ttl_seconds: int,
        breaker: CircuitBreaker,
        client: httpx.Client | None = None,
    ):
        self._base_url, self._key, self._algorithm = base_url.rstrip("/"), signing_key, algorithm
        self._ttl, self._breaker = token_ttl_seconds, breaker
        self._client = client or httpx.Client()

    def _token(self) -> str:
        if not self._key:
            raise DependencyUnavailableError("서비스 토큰 서명 키가 설정되지 않음")
        now = int(time.time())
        claims = {"sub": SERVICE_NAME, "aud": MEMBER_AUDIENCE, "iat": now, "exp": now + self._ttl}
        return jwt.encode(claims, self._key.replace("\\n", "\n"), algorithm=self._algorithm)

    def get_walking_condition(self, couple_id: str, timeout_seconds: float) -> WalkingCondition:
        """부부 걷기 조건을 읽음(재시도 없음).

        예외: 제한 시간 초과 · 차단기 열림 · 4xx/5xx · 해석 불가 응답이면 DependencyUnavailableError.
        """
        return self._breaker.call(lambda: self._request(couple_id, timeout_seconds))

    def _request(self, couple_id: str, timeout_seconds: float) -> WalkingCondition:
        url = self._base_url + WALKING_CONDITION_PATH.format(couple_id=couple_id)
        try:
            response = self._client.get(
                url, headers={"Authorization": f"Bearer {self._token()}"}, timeout=timeout_seconds
            )
        except httpx.TimeoutException as exc:
            raise DependencyUnavailableError("회원 서비스 응답 시간 초과") from exc
        except httpx.HTTPError as exc:
            raise DependencyUnavailableError(f"회원 서비스 연결 실패({type(exc).__name__})") from exc
        if response.status_code != 200:
            raise DependencyUnavailableError(f"회원 서비스 응답 {response.status_code}")
        try:
            body = response.json()
            level = body.get("weaker_fitness_level")
            return WalkingCondition(
                pseudonym_id=body["pseudonym_id"],
                consent_status=body["consent_status"],
                weaker_fitness_level=FitnessLevel(level) if level else None,
                age_band=body.get("age_band"),
                region_code=body.get("region_code"),
                profile_version=int(body["profile_version"]),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise DependencyUnavailableError("회원 서비스 응답 해석 실패") from exc
