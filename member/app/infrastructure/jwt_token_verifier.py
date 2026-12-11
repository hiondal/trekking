"""요청 토큰 검증 어댑터(TokenVerifierPort 구현): 로컬 JWT 직접 검증 또는 Gateway 클레임 머리 읽기."""
from collections.abc import Mapping
from typing import Any

import jwt

from app.application.models.auth import TokenClaims
from app.application.models.common import MemberError, unauthorized
from app.application.ports import TokenVerifierPort
from app.domain.enums import TokenKind
from app.infrastructure.jwt_token_issuer import ALGORITHM, normalize_pem

SERVICE_ALGORITHMS = ["RS256", "ES256"]  # 서비스 JWT는 호출 서비스가 정한 서명 방식(RSA 또는 타원곡선)을 받음


def _bearer(headers: Mapping[str, str]) -> str:
    value = headers.get("authorization") or headers.get("Authorization") or ""
    scheme, _, token = value.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthorized("UNAUTHORIZED", "로그인이 필요해요")
    return token


def _claims(kind: TokenKind, data: Mapping[str, Any]) -> TokenClaims:
    scope = data.get("scope") or []
    return TokenClaims(kind=kind, subject=str(data["sub"]), couple_id=data.get("couple_id"),
                       device_id=data.get("device_id"), key_id=data.get("key_id"),
                       roles=tuple(data.get("roles") or ()), scopes=tuple(scope if isinstance(scope, list) else [scope]),
                       accepted_parent_ids=tuple(data.get("accepted_parent_ids") or ()))


class JwtTokenVerifier(TokenVerifierPort):
    """AUTH_MODE=local_jwt: 서명 · 기한 · 종류를 직접 검증함. 서비스 JWT는 별도 공개 키 · aud · 호출 서비스 목록으로 검증함."""

    def __init__(self, public_key_pem: str, issuer: str, service_public_key_pem: str, service_audience: str,
                 allowed_callers: list[str]):
        self._public = normalize_pem(public_key_pem)
        self._issuer = issuer
        self._service_public = normalize_pem(service_public_key_pem)
        self._service_audience = service_audience
        self._allowed_callers = set(allowed_callers)

    def verify(self, headers: Mapping[str, str], kinds: set[TokenKind]) -> TokenClaims:
        """Bearer 토큰을 검증해 클레임을 반환함. 실패하면 401(자녀 링크 만료는 LINK_EXPIRED)."""
        token = _bearer(headers)
        if kinds == {TokenKind.SERVICE}:
            return self._verify_service(token)
        try:
            data = jwt.decode(token, self._public, algorithms=[ALGORITHM], issuer=self._issuer,
                              options={"require": ["exp", "sub", "typ"]})
        except jwt.ExpiredSignatureError:
            self._raise_expired(token, kinds)
            raise
        except jwt.PyJWTError as error:
            raise unauthorized("UNAUTHORIZED", "로그인이 필요해요") from error
        try:
            kind = TokenKind(data["typ"])
        except ValueError as error:
            raise unauthorized("UNAUTHORIZED", "로그인이 필요해요") from error
        if kind not in kinds:
            raise unauthorized("UNAUTHORIZED", "이 창구에서는 쓸 수 없는 로그인이에요")
        return _claims(kind, data)

    def _raise_expired(self, token: str, kinds: set[TokenKind]) -> None:
        """만료 토큰의 종류를 서명 검증 없이 읽어 자녀 링크면 LINK_EXPIRED, 아니면 UNAUTHORIZED로 알림."""
        try:
            unverified = jwt.decode(token, options={"verify_signature": False})
        except jwt.PyJWTError as error:
            raise unauthorized("UNAUTHORIZED", "로그인이 필요해요") from error
        if unverified.get("typ") == TokenKind.CHILD_LINK.value and TokenKind.CHILD_LINK in kinds:
            raise unauthorized("LINK_EXPIRED", "링크가 지났어요. 새 링크를 받아 주세요")
        raise unauthorized("UNAUTHORIZED", "로그인 시간이 지났어요. 다시 로그인해 주세요")

    def _verify_service(self, token: str) -> TokenClaims:
        try:
            data = jwt.decode(token, self._service_public, algorithms=SERVICE_ALGORITHMS,
                              audience=self._service_audience, options={"require": ["exp", "sub", "aud"]})
        except jwt.PyJWTError as error:
            raise unauthorized("UNAUTHORIZED", "서비스 인증에 실패했어요") from error
        if data["sub"] not in self._allowed_callers:
            raise unauthorized("UNAUTHORIZED", "허용되지 않은 호출 서비스예요")
        return TokenClaims(kind=TokenKind.SERVICE, subject=str(data["sub"]))


class GatewayClaimsVerifier(TokenVerifierPort):
    """AUTH_MODE=gateway_claims: API Gateway가 검증해 넘긴 클레임 머리(x-claim-*)만 읽음. 서명은 다시 보지 않음."""

    def verify(self, headers: Mapping[str, str], kinds: set[TokenKind]) -> TokenClaims:
        """클레임 머리에서 종류 · 주체를 읽어 허용 종류인지 확인함. 없으면 401."""
        lowered = {k.lower(): v for k, v in headers.items()}
        raw_kind, subject = lowered.get("x-claim-typ"), lowered.get("x-claim-sub")
        if not raw_kind or not subject:
            raise unauthorized("UNAUTHORIZED", "로그인이 필요해요")
        try:
            kind = TokenKind(raw_kind)
        except ValueError as error:
            raise unauthorized("UNAUTHORIZED", "로그인이 필요해요") from error
        if kind not in kinds:
            raise MemberError("UNAUTHORIZED", "이 창구에서는 쓸 수 없는 로그인이에요", 401)
        split = lambda name: tuple(p for p in lowered.get(name, "").split(",") if p)  # noqa: E731
        return TokenClaims(kind=kind, subject=subject, couple_id=lowered.get("x-claim-couple-id"),
                           device_id=lowered.get("x-claim-device-id"), key_id=lowered.get("x-claim-key-id"),
                           roles=split("x-claim-roles"), scopes=split("x-claim-scope"),
                           accepted_parent_ids=split("x-claim-accepted-parent-ids"))
