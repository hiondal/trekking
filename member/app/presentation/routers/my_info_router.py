"""부모님 본인 경로(/me/*, /couples/me/region): 연결 요청 · 공개 설정 · 내 정보 · 권리 요청 · 추천 지역."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import (
    ChildVisibilitySetting,
    ConnectionRequestListResponse,
    ConnectionResponseRequest,
    ConnectionResponseResult,
    MyInfoResponse,
    RegionUpdateRequest,
    RegionUpdateResponse,
    RightsRequestSubmitRequest,
    RightsRequestSubmitResponse,
    VisibilitySettingsResponse,
    VisibilitySettingUpdateRequest,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}}


def build_my_info_router(api: ApiContext) -> APIRouter:
    """부모님 접근 토큰(parentAuth)으로 부르는 본인 경로를 만듦."""
    router = APIRouter(tags=["Me"])
    Parent = Annotated[TokenClaims, Depends(api.guard(TokenKind.PARENT))]

    @router.get("/me/connection-requests", response_model=ConnectionRequestListResponse, responses=_ERRORS,
                operation_id="listMyConnectionRequests")
    def list_my_connection_requests(claims: Parent) -> ConnectionRequestListResponse:
        """내 앞 자녀 연결 요청."""
        return api.services().sharing.pending_requests(claims)

    @router.post("/me/connection-requests/{request_id}/response", response_model=ConnectionResponseResult,
                 response_model_exclude_none=True,
                 responses={**_ERRORS, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
                 operation_id="respondConnectionRequest")
    def respond_connection_request(request_id: str, body: ConnectionResponseRequest,
                                   claims: Parent) -> ConnectionResponseResult:
        """연결 요청 수락 · 거절."""
        return api.services().sharing.respond(claims, request_id, body.accept)

    @router.get("/me/visibility-settings", response_model=VisibilitySettingsResponse, responses=_ERRORS,
                operation_id="getVisibilitySettings")
    def get_visibility_settings(claims: Parent) -> VisibilitySettingsResponse:
        """자녀 공개 설정 보기."""
        return api.services().sharing.settings(claims)

    @router.patch("/me/visibility-settings", response_model=ChildVisibilitySetting,
                  responses={**_ERRORS, 409: {"model": ErrorResponse}}, operation_id="updateVisibilitySetting")
    def update_visibility_setting(body: VisibilitySettingUpdateRequest, claims: Parent) -> ChildVisibilitySetting:
        """공개 항목 켜고 끄기."""
        return api.services().sharing.update(claims, body)

    @router.put("/couples/me/region", response_model=RegionUpdateResponse, responses=_ERRORS,
                operation_id="updateCoupleRegion")
    def update_couple_region(body: RegionUpdateRequest, claims: Parent) -> RegionUpdateResponse:
        """추천 지역 바꾸기."""
        return api.services().couple.update_region(claims, body.region_code)

    @router.get("/me/info", response_model=MyInfoResponse, response_model_exclude_none=True, responses=_ERRORS,
                operation_id="getMyInfo")
    def get_my_info(claims: Parent) -> MyInfoResponse:
        """내 정보 보기."""
        return api.services().my_info.my_info(claims)

    @router.post("/me/rights-requests", status_code=201, response_model=RightsRequestSubmitResponse,
                 responses=_ERRORS, operation_id="submitRightsRequest")
    def submit_rights_request(body: RightsRequestSubmitRequest, claims: Parent) -> RightsRequestSubmitResponse:
        """권리 요청 접수."""
        return api.services().rights.submit(claims, body)

    return router
