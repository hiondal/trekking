"""인증 경로(/auth/*): 휴대폰 첫 연결 · 간편 핀 정하기 · 핀 로그인 · 토큰 갱신."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import (
    FirstConnectionRequest,
    FirstConnectionResponse,
    PinLoginRequest,
    PinSetupRequest,
    PinSetupResponse,
    TokenRefreshRequest,
    TokenResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 423: {"model": ErrorResponse},
           429: {"model": ErrorResponse}}


def build_auth_router(api: ApiContext) -> APIRouter:
    """부모님 기기 인증 경로를 만듦. 첫 연결 · 핀 로그인 · 토큰 갱신은 공개, 핀 정하기는 연결 단계 토큰이 필요함."""
    router = APIRouter(prefix="/auth", tags=["Auth"])

    @router.post("/first-connection", response_model=FirstConnectionResponse, responses={**_ERRORS, 410: {"model": ErrorResponse}},
                 operation_id="connectFirstDevice")
    def connect_first_device(body: FirstConnectionRequest) -> FirstConnectionResponse:
        """시작번호로 휴대폰 첫 연결."""
        return api.services().auth.first_connection(body.phone_number, body.start_code, body.device)

    @router.post("/pin", response_model=PinSetupResponse, responses={**_ERRORS, 409: {"model": ErrorResponse}},
                 operation_id="setupPin")
    def setup_pin(body: PinSetupRequest,
                  claims: Annotated[TokenClaims, Depends(api.guard(TokenKind.SETUP))]) -> PinSetupResponse:
        """간편 핀 정하기."""
        return api.services().auth.setup_pin(claims, body.pin)

    @router.post("/pin-login", response_model=TokenResponse, responses=_ERRORS, operation_id="loginWithPin")
    def login_with_pin(body: PinLoginRequest) -> TokenResponse:
        """간편 핀 로그인."""
        return api.services().auth.pin_login(body.device_id, body.pin)

    @router.post("/token/refresh", response_model=TokenResponse, responses=_ERRORS,
                 operation_id="refreshAccessToken")
    def refresh_access_token(body: TokenRefreshRequest) -> TokenResponse:
        """갱신 토큰 교체."""
        return api.services().auth.refresh(body.device_id, body.refresh_token)

    return router
