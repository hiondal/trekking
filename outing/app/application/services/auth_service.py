"""인증 서비스: 토큰 검증 포트 호출만 맡음(검증 방식은 포트 구현이 정함)."""

from dataclasses import dataclass

from app.application.models.common import AdminClaims, ChildLinkClaims, ParentClaims, unauthorized
from app.application.ports import ChildLinkKeyStatusPort, TokenVerifierPort


@dataclass
class AuthService:
    """부모님 · 자녀 · 운영자 토큰을 클레임으로 바꿈."""

    verifier: TokenVerifierPort
    key_status: ChildLinkKeyStatusPort | None = None

    def parent(self, token: str) -> ParentClaims:
        """부모님 접근 토큰 → 클레임."""
        return self.verifier.verify_parent(token)

    def child_link(self, token: str) -> ChildLinkClaims:
        """자녀 링크 열쇠 → 클레임. 서명이 맞아도 회원 서비스에서 폐기 · 만료된 열쇠는 401."""
        claims = self.verifier.verify_child_link(token)
        if self.key_status is not None and not self.key_status.is_active(claims.key_id or "", claims.child_id):
            raise unauthorized()
        return claims

    def admin(self, token: str) -> AdminClaims:
        """운영자 토큰 → 클레임."""
        return self.verifier.verify_admin(token)
