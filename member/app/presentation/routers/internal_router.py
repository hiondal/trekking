"""내부 경로(/internal/*): 코스 · 나들이 서비스가 부르는 걷기 조건(S-1)과 알림 대상(S-3). 서비스 JWT만 받음."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import NotificationTargetResponse, WalkingConditionResponse
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}}


def build_internal_router(api: ApiContext) -> APIRouter:
    """내부 서비스 인증(internalServiceAuth) 경로를 만듦. 사람 토큰은 검증기가 거부함."""
    router = APIRouter(prefix="/internal", tags=["Internal"])
    Service = Annotated[TokenClaims, Depends(api.guard(TokenKind.SERVICE))]

    @router.get("/couples/{couple_id}/walking-conditions", response_model=WalkingConditionResponse,
                response_model_exclude_none=True, responses=_ERRORS, operation_id="getWalkingConditions")
    def get_walking_conditions(couple_id: str, _caller: Service) -> WalkingConditionResponse:
        """S-1 부부 걷기 조건."""
        return api.services().couple_query.walking_conditions(couple_id)

    @router.get("/couples/{couple_id}/notification-targets", response_model=NotificationTargetResponse,
                responses=_ERRORS, operation_id="getNotificationTargets")
    def get_notification_targets(couple_id: str, _caller: Service) -> NotificationTargetResponse:
        """S-3 알림 대상."""
        return api.services().couple_query.notification_targets(couple_id)

    @router.get("/child-link-keys/{key_id}", responses=_ERRORS, operation_id="getChildLinkKeyStatus")
    def get_child_link_key_status(key_id: str, child_id: str, _caller: Service) -> dict[str, bool]:
        """나들이가 자녀 열쇠 폐기 · 만료를 확인하는 내부 창구(yaml 밖 추가, 클로니 확인 필요)."""
        return {"active": api.services().child_link.key_is_active(key_id, child_id)}

    return router
