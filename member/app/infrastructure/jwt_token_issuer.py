"""ES256 JWT 발급 어댑터(TokenIssuerPort 구현)와 토큰 해석 도우미."""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.application.models.auth import IssuedToken, RefreshTokenInfo, TokenPair
from app.application.ports import TokenIssuerPort
from app.domain.enums import TokenKind

ALGORITHM = "ES256"


def normalize_pem(value: str) -> str:
    """환경변수에 한 줄로 넣은 PEM의 '\\n' 표기를 실제 줄바꿈으로 바꿈."""
    return value.replace("\\n", "\n")


class JwtTokenIssuer(TokenIssuerPort):
    """부모님 · 연결 단계 · 자녀 링크 · 운영자 토큰을 하나의 서명 키로 발급함."""

    def __init__(self, private_key_pem: str, public_key_pem: str, key_id: str, issuer: str, clock_now):  # noqa: ANN001
        self._private = normalize_pem(private_key_pem)
        self._public = normalize_pem(public_key_pem)
        self._key_id = key_id
        self._issuer = issuer
        self._now = clock_now  # 현재 시각 공급 함수(ClockPort.now)

    def _encode(self, kind: TokenKind, subject: str, ttl: timedelta, extra: dict[str, Any]) -> IssuedToken:
        now = self._now()
        payload: dict[str, Any] = {"iss": self._issuer, "sub": subject, "typ": kind.value, "iat": now,
                                   "exp": now + ttl, "jti": str(uuid.uuid4()), **extra}
        token = jwt.encode(payload, self._private, algorithm=ALGORITHM, headers={"kid": self._key_id})
        return IssuedToken(token=token, expires_in=int(ttl.total_seconds()))

    def issue_parent_tokens(self, person_id: str, couple_id: str, device_id: str,
                            access_ttl_seconds: int, refresh_ttl_days: int) -> TokenPair:
        """접근 토큰(기기 묶임)과 갱신 토큰(기기 묶임 · 1회용 교체)을 만듦."""
        access = self._encode(TokenKind.PARENT, person_id, timedelta(seconds=access_ttl_seconds),
                              {"couple_id": couple_id, "device_id": device_id, "roles": ["PARENT"]})
        refresh = self._encode(TokenKind.REFRESH, person_id, timedelta(days=refresh_ttl_days),
                               {"device_id": device_id})
        return TokenPair(access=access, refresh_token=refresh.token)

    def issue_setup_token(self, person_id: str, couple_id: str, device_id: str, ttl_seconds: int) -> IssuedToken:
        """동의 · 핀 설정 창구만 부를 수 있는 연결 단계 토큰을 만듦."""
        return self._encode(TokenKind.SETUP, person_id, timedelta(seconds=ttl_seconds),
                            {"couple_id": couple_id, "device_id": device_id, "scope": ["consent", "pin_setup"]})

    def issue_child_link_key(self, key_id: str, child_id: str, scopes: list[str], accepted_parent_ids: list[str],
                             expires_at: datetime, couple_id: str | None = None) -> str:
        """자녀 링크 열쇠(Valet Key) 원문을 만듦. 만료는 발급 시각이 아니라 기록된 만료 시각에 맞춤.

        클레임은 나들이 yaml(childLinkKey)대로 자녀 번호(sub) · 부부 번호(couple_id) · 수락한 부모님 번호 목록임.
        """
        ttl = max(timedelta(seconds=1), expires_at - self._now())
        claims: dict[str, object] = {"key_id": key_id, "scope": scopes, "accepted_parent_ids": accepted_parent_ids}
        if couple_id:
            claims["couple_id"] = couple_id
        return self._encode(TokenKind.CHILD_LINK, child_id, ttl, claims).token

    def issue_operator_token(self, operator_id: str, roles: list[str], ttl_seconds: int) -> IssuedToken:
        """로컬 로그인 운영자 토큰을 만듦(역할 클레임 포함)."""
        return self._encode(TokenKind.OPERATOR, operator_id, timedelta(seconds=ttl_seconds), {"roles": roles})

    def read_refresh_token(self, token: str) -> RefreshTokenInfo | None:
        """서명 · 기한 · 종류가 맞는 갱신 토큰이면 정보를 반환하고, 아니면 None을 반환함."""
        try:
            claims = jwt.decode(token, self._public, algorithms=[ALGORITHM], issuer=self._issuer,
                                options={"require": ["exp", "sub", "typ"]})
        except jwt.PyJWTError:
            return None
        if claims.get("typ") != TokenKind.REFRESH.value or "device_id" not in claims:
            return None
        return RefreshTokenInfo(device_id=claims["device_id"], person_id=claims["sub"],
                                expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC))
