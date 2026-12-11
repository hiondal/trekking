"""서비스 간 호출용 짧은 기한 서비스 JWT 발급(기본 RS256, 로컬 키 쌍이 RSA)."""

import time
from collections.abc import Callable

import jwt

from app.application.models.common import DependencyUnavailableError


class ServiceTokenIssuer:
    """sub = 부르는 서비스, aud = 받는 서비스. 개인 키가 없으면 호출 자체를 막음(키 없이 호출 금지)."""

    def __init__(
        self,
        private_key_pem: str,
        service_name: str,
        ttl_seconds: int,
        algorithm: str = "RS256",
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._key = private_key_pem
        self._service_name = service_name
        self._algorithm = algorithm
        self._ttl = ttl_seconds
        self._clock = clock

    def issue(self, audience: str) -> str:
        """받는 서비스 앞 서비스 토큰. 키 미설정이면 DependencyUnavailableError."""
        if not self._key:
            raise DependencyUnavailableError("service token key is not configured")
        now = int(self._clock())
        claims = {
            "iss": self._service_name,
            "sub": self._service_name,
            "aud": audience,
            "iat": now,
            "exp": now + self._ttl,
        }
        return jwt.encode(claims, self._key, algorithm=self._algorithm)
