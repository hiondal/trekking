"""인증 서비스: 토큰 검증 포트 호출만 맡음(검증 방식은 포트 구현이 정함)."""

from dataclasses import dataclass

from app.application.models.common import AdminClaims, ChildLinkClaims, ParentClaims
from app.application.ports import TokenVerifierPort


@dataclass
class AuthService:
    """부모님 · 자녀 · 운영자 토큰을 클레임으로 바꿈."""

    verifier: TokenVerifierPort

    def parent(self, token: str) -> ParentClaims:
        """부모님 접근 토큰 → 클레임."""
        return self.verifier.verify_parent(token)

    def child_link(self, token: str) -> ChildLinkClaims:
        """자녀 링크 열쇠 → 클레임."""
        return self.verifier.verify_child_link(token)

    def admin(self, token: str) -> AdminClaims:
        """운영자 토큰 → 클레임."""
        return self.verifier.verify_admin(token)
