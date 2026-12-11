"""ES256 JWT 검증 어댑터(회원 서비스가 발급한 부모님 · 자녀 링크 · 운영자 토큰)."""

from typing import Any

import jwt

from app.application.models.common import AdminClaims, ChildLinkClaims, OutingError, ParentClaims, unauthorized
from app.application.ports import TokenVerifierPort


class JwtTokenVerifier(TokenVerifierPort):
    """공개 키로 서명 · 기한 · 발급자를 확인하고, aud 클레임이 있으면 이 서비스 이름이 들어 있는지 확인함."""

    def __init__(self, public_key_pem: str, issuer: str, service_name: str) -> None:
        self._public_key = public_key_pem
        self._issuer = issuer
        self._service_name = service_name

    def _decode(self, token: str) -> dict[str, Any]:
        """서명 · 기한 · 발급자 검증. 어느 하나라도 틀리면 401."""
        if not self._public_key:
            raise unauthorized()
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                self._public_key,
                algorithms=["ES256"],
                issuer=self._issuer,
                options={"require": ["exp", "sub"], "verify_aud": False},
            )
        except jwt.PyJWTError as exc:
            raise unauthorized() from exc
        audience = claims.get("aud")
        if audience is not None:
            allowed = [audience] if isinstance(audience, str) else list(audience)
            if self._service_name not in allowed:
                raise unauthorized()
        return claims

    def verify_parent(self, token: str) -> ParentClaims:
        """sub = 사람 번호, couple_id 필수, device_id 선택. 자녀 열쇠 · 운영자 토큰은 거부함."""
        claims = self._decode(token)
        couple_id = claims.get("couple_id")
        if (
            not couple_id
            or "accepted_parent_ids" in claims
            or claims.get("token_use") not in (None, "parent")
            or claims.get("typ") not in (None, "parent")
        ):
            raise unauthorized()
        device = claims.get("device_id")
        return ParentClaims(str(claims["sub"]), str(couple_id), str(device) if device else None)

    def verify_child_link(self, token: str) -> ChildLinkClaims:
        """sub = 자녀 번호, couple_id · accepted_parent_ids 필수, key_id는 열쇠 상태 확인에 씀."""
        claims = self._decode(token)
        couple_id = claims.get("couple_id")
        accepted = claims.get("accepted_parent_ids")
        if (
            not couple_id
            or not isinstance(accepted, list)
            or claims.get("token_use") not in (None, "child_link")
            or claims.get("typ") not in (None, "child_link")
        ):
            raise unauthorized()
        key_id = claims.get("key_id")
        return ChildLinkClaims(
            str(claims["sub"]), str(couple_id), tuple(str(item) for item in accepted), str(key_id) if key_id else None
        )

    def verify_admin(self, token: str) -> AdminClaims:
        """sub = 운영자 번호, roles 목록. 역할이 없는 사람 토큰은 빈 역할로 돌려 권한 단계에서 403이 되게 함."""
        claims = self._decode(token)
        roles = claims.get("roles", [])
        if not isinstance(roles, list):
            raise OutingError("UNAUTHORIZED", "다시 로그인해 주세요", 401)
        return AdminClaims(str(claims["sub"]), tuple(str(role) for role in roles))
