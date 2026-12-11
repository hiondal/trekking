"""요청 인증 의존성: 토큰 검증 · 기기 상태 · 링크 열쇠 상태 확인과 서비스 묶음 접근을 한곳에 모음."""
from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPBearer

from app.application.models.auth import TokenClaims
from app.application.ports import TokenVerifierPort
from app.application.services import MemberServices
from app.domain.enums import TokenKind

_bearer_scheme = HTTPBearer(auto_error=False, bearerFormat="JWT")  # 문서(OpenAPI)에 자물쇠를 표시하는 용도


class ApiContext:
    """라우터들이 공유하는 지연 조립 문맥. 서비스 묶음과 토큰 검증기는 처음 필요할 때 한 번만 만듦."""

    def __init__(self, service_factory: Callable[[], MemberServices], verifier_factory: Callable[[], TokenVerifierPort],
                 service: MemberServices | None = None, verifier: TokenVerifierPort | None = None):
        self._service_factory, self._verifier_factory = service_factory, verifier_factory
        self._service, self._verifier = service, verifier

    def services(self) -> MemberServices:
        """서비스 묶음을 반환함(주입된 값 우선, 없으면 최초 호출 때 조립)."""
        if self._service is None:
            self._service = self._service_factory()
        return self._service

    def verifier(self) -> TokenVerifierPort:
        """토큰 검증기를 반환함(주입된 값 우선, 없으면 최초 호출 때 조립)."""
        if self._verifier is None:
            self._verifier = self._verifier_factory()
        return self._verifier

    def guard(self, *kinds: TokenKind) -> Callable[..., TokenClaims]:
        """허용 토큰 종류를 받아 FastAPI 의존성을 만듦. 부모님 · 연결 단계 토큰은 기기 상태, 링크 열쇠는 열쇠 기록을 다시 확인함."""
        allowed = set(kinds)

        def dependency(request: Request, _credentials=Depends(_bearer_scheme)) -> TokenClaims:  # noqa: ANN001
            claims = self.verifier().verify(dict(request.headers), allowed)
            if claims.kind in (TokenKind.PARENT, TokenKind.SETUP):
                self.services().auth.ensure_device_active(claims)
            elif claims.kind == TokenKind.CHILD_LINK:
                self.services().child_link.ensure_key_active(claims)
            return claims

        return dependency
