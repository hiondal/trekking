"""운영자 경로(/admin/*): 로컬 로그인 · 권리 요청 목록 · 처리 결과 등록."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import (
    OperatorLocalLoginRequest,
    OperatorTokenResponse,
    RightsRequestListResponse,
    RightsResolutionRequest,
    RightsResolutionResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import RightsRequestStatus, TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}}


def build_admin_rights_router(api: ApiContext) -> APIRouter:
    """운영자 토큰(adminAuth)과 역할 RIGHTS_HANDLER가 필요한 경로를 만듦. 로컬 로그인만 공개이며 설정으로 꺼짐."""
    router = APIRouter(prefix="/admin", tags=["Admin"])
    Operator = Annotated[TokenClaims, Depends(api.guard(TokenKind.OPERATOR))]

    @router.post("/auth/local-login", response_model=OperatorTokenResponse,
                 responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse},
                            404: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
                 operation_id="loginOperatorLocal")
    def login_operator_local(body: OperatorLocalLoginRequest) -> OperatorTokenResponse:
        """운영자 로컬 로그인."""
        return api.services().auth.operator_login(body.operator_id, body.access_code)

    @router.get("/rights-requests", response_model=RightsRequestListResponse, response_model_exclude_none=True,
                responses=_ERRORS, operation_id="listRightsRequests")
    def list_rights_requests(claims: Operator, status: RightsRequestStatus | None = None) -> RightsRequestListResponse:
        """권리 요청 목록."""
        return api.services().rights.list_requests(claims, status)

    @router.post("/rights-requests/{request_id}/resolution", response_model=RightsResolutionResponse,
                 responses={**_ERRORS, 400: {"model": ErrorResponse}, 404: {"model": ErrorResponse},
                            409: {"model": ErrorResponse}}, operation_id="resolveRightsRequest")
    def resolve_rights_request(request_id: str, body: RightsResolutionRequest,
                               claims: Operator) -> RightsResolutionResponse:
        """권리 요청 처리 결과 등록."""
        return api.services().rights.resolve(claims, request_id, body)

    return router
