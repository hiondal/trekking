"""걷기 라우터: 함께 걷기 시작 · 상태 · 알림 · 위치 · 쉼 · 마침."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.application.container import ServiceContainer
from app.application.models.common import ParentClaims, RecordedResponse
from app.application.models.walk import (
    LocationBatchAcceptedResponse,
    LocationBatchRequest,
    LocationNoticeListResponse,
    LocationPauseRequest,
    LocationPauseResponse,
    MemoryMapEnableResponse,
    NotificationReceiptRequest,
    OutingFinishRequest,
    OutingFinishResponse,
    OutingNotificationListResponse,
    OutingReadyRequest,
    OutingReadyResponse,
    OutingStartRequest,
    OutingStatusResponse,
    PendingInvitationListResponse,
    RestAlertAckRequest,
    RestAlertAckResponse,
    RestAlertRequest,
    RestSignalRequest,
    RestStartAcceptedResponse,
    RestStartRequest,
    StillWalkingResponse,
)
from app.presentation.auth import parent_claims, services
from app.presentation.routers.common import OpaqueIdPath, OutingIdPath, respond

router = APIRouter(tags=["walk"])
Claims = Annotated[ParentClaims, Depends(parent_claims)]
Services = Annotated[ServiceContainer, Depends(services)]


@router.post("/outings", operation_id="startOuting")
def start_outing(body: OutingStartRequest, claims: Claims, svc: Services) -> JSONResponse:
    """함께 걷기 시작(처음 201, 같은 요청 번호 다시 200)."""
    code, result = svc.walk_start.start(claims, body)
    return respond(code, result)


@router.get("/outings/invitations", response_model=PendingInvitationListResponse, operation_id="getPendingInvitations")
def pending_invitations(claims: Claims, svc: Services) -> PendingInvitationListResponse:
    """내가 받은 함께 걷기 초대."""
    return svc.walk_start.invitations(claims)


@router.get(
    "/outings/location-notices", response_model=LocationNoticeListResponse, operation_id="getUnseenLocationNotices"
)
def unseen_location_notices(claims: Claims, svc: Services) -> LocationNoticeListResponse:
    """아직 못 본 위치 보임 통보."""
    return svc.location_notice.unseen(claims)


@router.get("/outings/{outing_id}", response_model=OutingStatusResponse, operation_id="getOuting")
def get_outing(outing_id: OutingIdPath, claims: Claims, svc: Services) -> OutingStatusResponse:
    """나들이 상태 조회."""
    return svc.walk_start.status(claims, outing_id)


@router.get(
    "/outings/{outing_id}/notifications",
    response_model=OutingNotificationListResponse,
    operation_id="listOutingNotifications",
)
def list_notifications(
    outing_id: OutingIdPath,
    claims: Claims,
    svc: Services,
    after: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> OutingNotificationListResponse:
    """화면 알림 조회(앱 푸시 대체 창구)."""
    return svc.notifications.list(claims, outing_id, after, limit)


@router.post(
    "/notifications/{notification_id}/receipt",
    response_model=RecordedResponse,
    operation_id="recordNotificationReceipt",
)
def record_receipt(
    notification_id: OpaqueIdPath, body: NotificationReceiptRequest, claims: Claims, svc: Services
) -> RecordedResponse:
    """휴대폰 받음 신호."""
    return svc.notifications.receipt(claims, notification_id, body.received_at)


@router.post("/outings/{outing_id}/readiness", response_model=OutingReadyResponse, operation_id="markOutingReady")
def mark_ready(outing_id: OutingIdPath, body: OutingReadyRequest, claims: Claims, svc: Services) -> OutingReadyResponse:
    """초대받은 분의 준비 완료."""
    return svc.walk_start.ready(claims, outing_id, body)


@router.post(
    "/outings/{outing_id}/locations",
    status_code=202,
    response_model=LocationBatchAcceptedResponse,
    operation_id="submitLocationBatch",
)
def submit_locations(
    outing_id: OutingIdPath, body: LocationBatchRequest, claims: Claims, svc: Services
) -> LocationBatchAcceptedResponse:
    """위치 묶음 접수(DB를 거치지 않고 대기열에 넣고 202)."""
    return svc.location_ingest.submit(claims, outing_id, body)


@router.post(
    "/outings/{outing_id}/location-pause", response_model=LocationPauseResponse, operation_id="toggleLocationPause"
)
def toggle_pause(
    outing_id: OutingIdPath, body: LocationPauseRequest, claims: Claims, svc: Services
) -> LocationPauseResponse:
    """내 위치 잠깐 멈추기 · 다시 켜기."""
    return svc.location_pause.toggle(claims, outing_id, body)


@router.post("/outings/{outing_id}/rest-alerts", operation_id="submitRestAlert")
def submit_rest_alert(outing_id: OutingIdPath, body: RestAlertRequest, claims: Claims, svc: Services) -> JSONResponse:
    """쉬어가자 알림 접수(새 알림 202, 같은 알림 번호 200)."""
    code, result = svc.rest_alert.submit(claims, outing_id, body)
    return respond(code, result)


@router.post(
    "/outings/{outing_id}/rest-alerts/{alert_id}/ack",
    response_model=RestAlertAckResponse,
    operation_id="acknowledgeRestAlert",
)
def acknowledge_rest_alert(
    outing_id: OutingIdPath, alert_id: OpaqueIdPath, body: RestAlertAckRequest, claims: Claims, svc: Services
) -> RestAlertAckResponse:
    """쉬어가자 알림 확인."""
    return svc.rest_alert.acknowledge(claims, outing_id, alert_id, body)


@router.post("/outings/{outing_id}/rest-signals", operation_id="sendRestSignal")
def send_rest_signal(outing_id: OutingIdPath, body: RestSignalRequest, claims: Claims, svc: Services) -> JSONResponse:
    """'우리 쉼' 신호(새 신호 202, 같은 번호 · 연타 200)."""
    code, result = svc.rest_signal.send(claims, outing_id, body)
    return respond(code, result)


@router.post(
    "/outings/{outing_id}/rests", status_code=202, response_model=RestStartAcceptedResponse, operation_id="startRest"
)
def start_rest(
    outing_id: OutingIdPath, body: RestStartRequest, claims: Claims, svc: Services
) -> RestStartAcceptedResponse:
    """쉼 시작(응원 열림은 안쪽 사건으로 이어짐)."""
    return svc.rest.start(claims, outing_id, body)


@router.post(
    "/outings/{outing_id}/still-walking", response_model=StillWalkingResponse, operation_id="confirmStillWalking"
)
def confirm_still_walking(outing_id: OutingIdPath, claims: Claims, svc: Services) -> StillWalkingResponse:
    """'아직 걷고 계세요?' 응답."""
    return svc.inactivity.still_walking(claims, outing_id)


@router.post("/outings/{outing_id}/finish", response_model=OutingFinishResponse, operation_id="finishOuting")
def finish_outing(
    outing_id: OutingIdPath, body: OutingFinishRequest, claims: Claims, svc: Services
) -> OutingFinishResponse:
    """나들이 마치기."""
    return svc.finish.finish(claims, outing_id, body)


@router.post(
    "/outings/{outing_id}/location-notice/seen", response_model=RecordedResponse, operation_id="markLocationNoticeSeen"
)
def mark_notice_seen(outing_id: OutingIdPath, claims: Claims, svc: Services) -> RecordedResponse:
    """위치 보임 통보 확인 표시."""
    return svc.location_notice.mark_seen(claims, outing_id)


@router.post("/outings/{outing_id}/memory-map", response_model=MemoryMapEnableResponse, operation_id="enableMemoryMap")
def enable_memory_map(outing_id: OutingIdPath, claims: Claims, svc: Services) -> MemoryMapEnableResponse:
    """추억 지도 1년 남기기 동의."""
    return svc.memory_map.enable(claims, outing_id)
