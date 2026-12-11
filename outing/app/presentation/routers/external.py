"""부모님 토큰이 아닌 호출자: 자녀 링크 응원 · 운영자 위치 요청."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.application.container import ServiceContainer
from app.application.models.cheerpoint import CheerSendRequest
from app.application.models.common import AdminClaims, ChildLinkClaims
from app.application.models.walk import AdminLocationRequest, AdminLocationResult
from app.presentation.auth import admin_claims, child_link_claims, services
from app.presentation.routers.common import respond

router = APIRouter(tags=["external"])
Services = Annotated[ServiceContainer, Depends(services)]


@router.post("/child-link/cheers", operation_id="sendChildCheer")
def send_child_cheer(
    body: CheerSendRequest, claims: Annotated[ChildLinkClaims, Depends(child_link_claims)], svc: Services
) -> JSONResponse:
    """자녀 응원 미리 보내기(처음 201, 같은 요청 번호 200)."""
    code, result = svc.cheer_send.send(claims, body)
    return respond(code, result)


@router.post("/admin/location-requests", response_model=AdminLocationResult, operation_id="processAdminLocationRequest")
def process_admin_location_request(
    body: AdminLocationRequest, claims: Annotated[AdminClaims, Depends(admin_claims)], svc: Services
) -> AdminLocationResult:
    """위치 권리 요청 처리(위치 업무 역할만)."""
    return svc.admin_location.process(claims, body)
