"""기기 경로(/devices/*): 끊을 수 있는 휴대폰 보기 · 연결 끊기(부모님 토큰 또는 자녀 링크 열쇠)."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import DeviceDisconnectResponse, DisconnectableDeviceListResponse
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}}


def build_device_router(api: ApiContext) -> APIRouter:
    """부부와 연결을 수락받은 자녀가 휴대폰 연결을 끊는 경로를 만듦."""
    router = APIRouter(prefix="/devices", tags=["Device"])
    caller = Depends(api.guard(TokenKind.PARENT, TokenKind.CHILD_LINK))

    @router.get("/disconnectable", response_model=DisconnectableDeviceListResponse, response_model_exclude_none=True,
                responses=_ERRORS, operation_id="listDisconnectableDevices")
    def list_disconnectable_devices(claims: Annotated[TokenClaims, caller]) -> DisconnectableDeviceListResponse:
        """끊을 수 있는 휴대폰 목록."""
        return api.services().device.list_disconnectable(claims)

    @router.post("/{device_id}/disconnect", response_model=DeviceDisconnectResponse, responses=_ERRORS,
                 operation_id="disconnectDevice")
    def disconnect_device(device_id: str, claims: Annotated[TokenClaims, caller]) -> DeviceDisconnectResponse:
        """휴대폰 연결 끊기."""
        return api.services().device.disconnect(claims, device_id)

    return router
