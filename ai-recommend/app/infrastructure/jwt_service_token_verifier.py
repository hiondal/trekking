"""ServiceTokenVerifierPort 구현(내부 서비스 토큰 JWT RS256 확인, PyJWT)."""
from collections.abc import Callable
from typing import Any

import jwt

from app.application.models import AiRecommendError, ServiceClaims
from app.application.ports import ServiceTokenVerifierPort

Decoder = Callable[..., dict[str, Any]]


class JwtServiceTokenVerifier(ServiceTokenVerifierPort):
    """운영 도구 · 정기 작업이 서명한 토큰을 공개 키로 확인함(이 서비스는 서명하지 않음).

    확인 항목: 서명(RS256) · 만료(exp) · 발급자(iss) · 대상(aud) · 범위(scope, 공백 구분 문자열 또는 목록).
    """

    def __init__(self, issuer: str, audience: str, public_key: str, decoder: Decoder = jwt.decode) -> None:
        self.issuer = issuer
        self.audience = audience
        self.public_key = public_key
        self.decoder = decoder

    def verify(self, authorization: str | None, required_scope: str) -> ServiceClaims:
        """Bearer 토큰 확인. 없음 · 만료 · 서명 불일치 → UNAUTHORIZED 401, 범위 없음 → FORBIDDEN 403."""
        if not authorization or not authorization.startswith("Bearer "):
            raise AiRecommendError("UNAUTHORIZED", "서비스 토큰이 없음", 401)
        token = authorization.removeprefix("Bearer ").strip()
        try:
            claims = self.decoder(token, self.public_key, algorithms=["RS256"], audience=self.audience,
                                  issuer=self.issuer, options={"require": ["exp", "iss", "aud", "sub"]})
        except jwt.PyJWTError as error:
            raise AiRecommendError("UNAUTHORIZED", "서비스 토큰이 올바르지 않음", 401) from error
        raw_scope = claims.get("scope", "")
        scopes = frozenset(raw_scope.split() if isinstance(raw_scope, str) else [str(item) for item in raw_scope])
        if required_scope not in scopes:
            raise AiRecommendError("FORBIDDEN", f"권한 범위 없음: {required_scope}", 403)
        return ServiceClaims(subject=str(claims.get("sub")), scopes=scopes)
