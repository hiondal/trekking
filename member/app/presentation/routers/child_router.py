"""자녀 링크 경로(/child-link/*): 링크 화면 · 번호 재확인 · 연결 요청 · 결과 · 새 링크."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header

from app.application.models.api import (
    AcceptedResponse,
    ChildConnectionRequest,
    ChildConnectionRequestResponse,
    ChildConnectionResultResponse,
    ChildDeviceVerificationRequest,
    ChildDeviceVerificationResponse,
    ChildLinkReissueRequest,
    ChildLinkViewResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}}
DeviceMarker = Annotated[str, Header(alias="X-Device-Marker", min_length=1, max_length=128)]


def build_child_router(api: ApiContext) -> APIRouter:
    """자녀가 링크 열쇠로 부모님께 연결을 요청하는 경로를 만듦. 새 링크 요청만 공개 경로임."""
    router = APIRouter(prefix="/child-link", tags=["ChildLink"])
    Child = Annotated[TokenClaims, Depends(api.guard(TokenKind.CHILD_LINK))]

    @router.get("", response_model=ChildLinkViewResponse, responses=_ERRORS, operation_id="openChildLink")
    def open_child_link(claims: Child, device_marker: DeviceMarker) -> ChildLinkViewResponse:
        """자녀 링크 화면."""
        return api.services().child_link.open(claims, device_marker)

    @router.post("/device-verification", response_model=ChildDeviceVerificationResponse,
                 responses={**_ERRORS, 423: {"model": ErrorResponse}}, operation_id="verifyChildDevice")
    def verify_child_device(body: ChildDeviceVerificationRequest, claims: Child,
                            device_marker: DeviceMarker) -> ChildDeviceVerificationResponse:
        """자녀 번호 재확인."""
        return api.services().child_link.verify_device(claims, device_marker, body.verification_code)

    @router.post("/connection-requests", status_code=201, response_model=ChildConnectionRequestResponse,
                 responses={**_ERRORS, 404: {"model": ErrorResponse}}, operation_id="requestChildConnection")
    def request_child_connection(body: ChildConnectionRequest, claims: Child) -> ChildConnectionRequestResponse:
        """자녀 연결 요청."""
        return api.services().child_link.request_connection(claims, body)

    @router.get("/connection-requests", response_model=ChildConnectionResultResponse, responses=_ERRORS,
                operation_id="getChildConnectionResults")
    def get_child_connection_results(claims: Child) -> ChildConnectionResultResponse:
        """부모님별 연결 결과."""
        return api.services().child_link.results(claims)

    @router.post("/reissue", status_code=202, response_model=AcceptedResponse, response_model_exclude_none=True,
                 responses={400: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
                 operation_id="reissueChildLink")
    def reissue_child_link(body: ChildLinkReissueRequest) -> AcceptedResponse:
        """새 링크 요청(공개 경로, 등록 여부와 상관없이 같은 응답)."""
        return api.services().child_link.reissue(body.child_phone_number)

    return router
