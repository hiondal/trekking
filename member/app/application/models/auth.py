"""인증 모델: 토큰 클레임 · 발급 토큰 · 운영자 계정."""
from dataclasses import dataclass, field
from datetime import datetime

from app.domain.enums import TokenKind


@dataclass(frozen=True)
class TokenClaims:
    """검증을 마친 토큰 클레임(sub · couple_id · typ · device_id · roles · accepted_parent_ids)."""

    kind: TokenKind
    subject: str
    couple_id: str | None = None
    device_id: str | None = None
    key_id: str | None = None
    roles: tuple[str, ...] = ()
    scopes: tuple[str, ...] = ()
    accepted_parent_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class IssuedToken:
    """발급한 토큰과 남은 초."""

    token: str
    expires_in: int


@dataclass(frozen=True)
class TokenPair:
    """접근 토큰 + 갱신 토큰(갱신 토큰은 원문을 응답으로만 내보내고 해시만 저장)."""

    access: IssuedToken
    refresh_token: str


@dataclass(frozen=True)
class RefreshTokenInfo:
    """서명 · 기한을 확인한 갱신 토큰 정보."""

    device_id: str
    person_id: str
    expires_at: datetime


@dataclass(frozen=True)
class OperatorAccount:
    """운영자 시드 계정(출입 번호는 해시만)."""

    operator_id: str
    access_code_hash: str
    roles: list[str] = field(default_factory=list)
