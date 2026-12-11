"""걷기 묶음 요청 · 응답 모델(API 계약 snake_case)."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.domain.walk.enums import (
    AlertStatus,
    AlertTarget,
    DepartureCheck,
    OutingStatus,
    ParticipantStatus,
    PauseAction,
    SignalResult,
)


class HealthResponse(BaseModel):
    """살아 있음 응답."""

    status: Literal["UP"] = "UP"
    service: str
    version: str
    checked_at: datetime


class ReadinessResponse(BaseModel):
    """준비 확인 응답."""

    status: Literal["READY", "NOT_READY"]
    checks: dict[str, str]
    checked_at: datetime


class OutingStartRequest(BaseModel):
    """함께 걷기 시작 요청."""

    course_id: UUID
    bundle_version: int
    start_request_id: UUID
    pacesetter_person_id: str = Field(min_length=1, max_length=64)
    weather_warning_acknowledged: StrictBool = False


class OutingStartResponse(BaseModel):
    """함께 걷기 시작 응답."""

    result: Literal["CREATED", "JOINED_EXISTING", "WEATHER_WARNING_CONFIRM_REQUIRED"]
    outing_id: str | None
    status: OutingStatus | None
    course_id: str
    weather_warning: bool
    departure_check: DepartureCheck
    message: str


class PendingInvitation(BaseModel):
    """참여 대기 요청 한 건."""

    outing_id: str
    course_id: str
    course_name: str | None
    requested_at: datetime
    weather_warning: bool


class PendingInvitationListResponse(BaseModel):
    """참여 대기 요청 목록."""

    invitations: list[PendingInvitation]


class OutingReadyRequest(BaseModel):
    """준비(위치 동의 · 권한) 요청."""

    location_consent_version: str = Field(min_length=1, max_length=32)
    permissions_granted: StrictBool
    location_visible_to_partner: StrictBool = False


class OutingReadyResponse(BaseModel):
    """준비 응답."""

    outing_id: str
    status: OutingStatus
    started_at: datetime | None = None
    config_version: int | None = None
    location_interval_seconds: int | None = None
    message: str


class OutingParticipantView(BaseModel):
    """나들이 상태 조회의 참여자 칸."""

    relation: Literal["ME", "PARTNER"]
    status: ParticipantStatus
    ready_at: datetime | None
    location_visible_to_partner: bool
    last_location_at: datetime | None


class OutingStatusResponse(BaseModel):
    """나들이 상태 조회 응답."""

    outing_id: str
    course_id: str
    course_name: str | None
    status: OutingStatus
    bundle_version: int
    config_version: int | None
    weather_warning: bool
    started_at: datetime | None
    finished_at: datetime | None
    participants: list[OutingParticipantView]
    updated_at: datetime


class OutingNotification(BaseModel):
    """화면 알림 한 건."""

    notification_id: str
    notification_type: str
    occurred_at: datetime
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class OutingNotificationListResponse(BaseModel):
    """화면 알림 목록."""

    items: list[OutingNotification]
    next_cursor: str | None
    poll_interval_seconds: int


class LocationPointIn(BaseModel):
    """위치 점 한 개."""

    seq: int = Field(ge=0)
    recorded_at: datetime
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy_meters: float = Field(ge=0)
    active: bool = True


class LocationBatchRequest(BaseModel):
    """위치 묶음."""

    points: list[LocationPointIn] = Field(min_length=1, max_length=1000)


class LocationBatchAcceptedResponse(BaseModel):
    """위치 묶음 접수."""

    receipt_id: str
    accepted_count: int


class LocationPauseRequest(BaseModel):
    """위치 수집 잠깐 멈춤 · 다시 켜기."""

    action: PauseAction
    pressed_at: datetime


class LocationPauseResponse(BaseModel):
    """멈춤 결과."""

    paused: bool
    message: str


class RestAlertRequest(BaseModel):
    """쉬어가자 알림 판정 전달."""

    alert_id: str = Field(min_length=1, max_length=64)
    rest_stop_id: str = Field(min_length=1, max_length=64)
    decided_at: datetime
    target: AlertTarget


class RestAlertAcceptedResponse(BaseModel):
    """쉬어가자 알림 접수."""

    alert_id: str
    duplicate: bool
    delayed_minutes: int = 0


class RestAlertAckRequest(BaseModel):
    """알림 확인."""

    acknowledged_at: datetime


class RestAlertAckResponse(BaseModel):
    """알림 확인 결과."""

    alert_id: str
    status: AlertStatus


class NotificationReceiptRequest(BaseModel):
    """휴대폰 받음 신호."""

    received_at: datetime


class RestSignalRequest(BaseModel):
    """'우리 쉼' 신호(누른 사람 · 까닭 칸 없음)."""

    model_config = ConfigDict(extra="forbid")

    signal_id: UUID
    pressed_at: datetime
    distance_to_rest_meters: int | None = Field(default=None, ge=0)


class RestSignalResponse(BaseModel):
    """'우리 쉼' 결과."""

    signal_id: str
    result: SignalResult
    delayed_minutes: int = 0
    message: str


class RestStartRequest(BaseModel):
    """쉼 시작."""

    rest_id: str = Field(min_length=1, max_length=64)
    rest_stop_id: str = Field(min_length=1, max_length=64)
    started_at: datetime


class RestStartAcceptedResponse(BaseModel):
    """쉼 시작 접수."""

    rest_id: str
    duplicate: bool


class StillWalkingResponse(BaseModel):
    """아직 걷는 중 응답."""

    outing_id: str
    participant_status: ParticipantStatus


class MeasuredValues(BaseModel):
    """휴대폰 측정값."""

    walked_minutes: int | None = Field(default=None, ge=0)
    distance_meters: int | None = Field(default=None, ge=0)
    rest_count: int | None = Field(default=None, ge=0)


class OutingFinishRequest(BaseModel):
    """마침 요청."""

    finish_request_id: UUID
    finish_type: Literal["ARRIVAL", "MIDWAY"]
    finished_at: datetime
    measured: MeasuredValues | None = None


class OutingFinishResponse(BaseModel):
    """마침 응답."""

    outing_id: str
    outing_status: OutingStatus
    participant_status: ParticipantStatus
    outing_closed: bool
    message: str


class LocationNotice(BaseModel):
    """위치 보임 통보."""

    outing_id: str
    outing_date: date
    message: str


class LocationNoticeListResponse(BaseModel):
    """위치 보임 통보 목록."""

    notices: list[LocationNotice]


class MemoryMapEnableResponse(BaseModel):
    """추억 지도 켬 결과."""

    outing_id: str
    retention_until: date
    message: str


class AdminLocationRequest(BaseModel):
    """운영자 위치 요청."""

    request_type: Literal[
        "DELETE_LOCATION_HISTORY", "WITHDRAW_LOCATION_CONSENT", "DISABLE_MEMORY_MAP", "BULK_DELETE_EXPIRED"
    ]
    person_id: str | None = Field(default=None, max_length=64)
    outing_id: UUID | None = None
    base_date: date | None = None
    rights_request_id: str = Field(min_length=1, max_length=64)


class AdminLocationResult(BaseModel):
    """운영자 위치 요청 결과."""

    request_type: str
    rights_request_id: str
    processed_count: int
    processed_at: datetime
