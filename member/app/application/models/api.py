"""API 요청 · 응답 모델(member-service-api.yaml 스키마와 같은 이름 · 칸)."""
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StrictBool

from app.domain.enums import (
    AgeBand,
    ConsentType,
    CoupleConsentStatus,
    FitnessLevel,
    OperatorRole,
    Platform,
    RightsRequestStatus,
    RightsRequestType,
    SmsDeliveryStatus,
    VisibilityItem,
    WalkingPaceOption,
)

PhoneNumber = Annotated[str, Field(pattern=r"^010[0-9]{8}$")]
Appellation = Annotated[str, Field(min_length=1, max_length=10)]
RegionCode = Annotated[str, Field(pattern=r"^[A-Z0-9-]{2,32}$")]
Nickname = Annotated[str, Field(min_length=1, max_length=10, pattern=r"^[가-힣A-Za-z0-9]+( [가-힣A-Za-z0-9]+)*$")]
Uuid = Annotated[str, Field(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")]


class HealthResponse(BaseModel):
    """기동 확인 응답."""

    status: Literal["UP"]
    service: str
    version: str
    checked_at: datetime


class ReadinessResponse(BaseModel):
    """준비 확인 응답."""

    status: Literal["READY", "NOT_READY"]
    checks: dict[str, str]
    checked_at: datetime


class AcceptedResponse(BaseModel):
    """접수 응답."""

    accepted: bool
    message: str | None = None


class ResendAcceptedResponse(BaseModel):
    """재발송 접수 응답."""

    accepted: bool
    remaining_today: int


class ParentNumberEntry(BaseModel):
    """대리등록 번호 한 칸."""

    phone_number: PhoneNumber
    appellation: Appellation


class ParentRegistrationRequest(BaseModel):
    """두 분 번호 등록 요청."""

    parents: list[ParentNumberEntry] = Field(min_length=2, max_length=2)
    child_phone_number: PhoneNumber
    child_phone_consent: StrictBool
    parents_notified: StrictBool


class ParentRegistrationResult(BaseModel):
    """번호별 등록 결과."""

    phone_number_masked: str
    appellation: str
    status: Literal["CODE_SENT", "ALREADY_REGISTERED"]


class ParentRegistrationResponse(BaseModel):
    """두 분 번호 등록 응답."""

    child_link_key: str
    child_link_key_expires_at: datetime
    results: list[ParentRegistrationResult]


class VerificationResendRequest(BaseModel):
    """확인번호 다시 보내기 요청."""

    phone_number: PhoneNumber


class VerificationConfirmRequest(BaseModel):
    """확인번호 넣기 요청."""

    phone_number: PhoneNumber
    verification_code: Annotated[str, Field(pattern=r"^[0-9]{4,8}$")]


class VerificationConfirmResponse(BaseModel):
    """확인번호 넣기 응답."""

    confirmed: bool
    next_step: Literal["PROFILE_SETUP", "WAIT_OTHER"]
    unconfirmed_numbers: list[str] = Field(default_factory=list)


class NicknameSuggestionResponse(BaseModel):
    """닉네임 추천 응답."""

    suggested_nickname: str


class ParentProfileEntry(BaseModel):
    """부모님 한 분 준비 정보(병명 · 통증 · 몸 상태 칸 없음)."""

    phone_number: PhoneNumber
    age_band: AgeBand
    walking_pace: WalkingPaceOption


class CoupleProfileRequest(BaseModel):
    """두 분 정보 준비 요청."""

    couple_nickname: Nickname
    parents: list[ParentProfileEntry] = Field(min_length=2, max_length=2)
    region_code: RegionCode | None = None


class CoupleProfileResponse(BaseModel):
    """두 분 정보 준비 응답."""

    couple_status: Literal["PROXY_REGISTERED"]
    delete_scheduled_at: datetime


class StartMessageStatusItem(BaseModel):
    """번호별 시작 문자 상태."""

    phone_number_masked: str
    appellation: str
    status: SmsDeliveryStatus
    last_attempt_at: datetime | None = None


class StartMessageStatusResponse(BaseModel):
    """시작 문자 상태 응답."""

    items: list[StartMessageStatusItem]


class StartMessageResendRequest(BaseModel):
    """시작 문자 다시 보내기 요청."""

    phone_number: PhoneNumber


class DeviceInfo(BaseModel):
    """첫 연결 기기 정보."""

    platform: Platform
    model: Annotated[str, Field(max_length=64)] | None = None
    app_version: Annotated[str, Field(max_length=20)] | None = None
    push_token: Annotated[str, Field(min_length=1, max_length=512)]


class FirstConnectionRequest(BaseModel):
    """휴대폰 첫 연결 요청."""

    phone_number: PhoneNumber
    start_code: Annotated[str, Field(pattern=r"^[0-9]{6,8}$")]
    device: DeviceInfo


class FirstConnectionResponse(BaseModel):
    """휴대폰 첫 연결 응답."""

    device_id: str
    setup_token: str
    setup_token_expires_in: int
    next_step: Literal["CONSENT", "PIN_SETUP"]


class PinSetupRequest(BaseModel):
    """간편 핀 정하기 요청."""

    pin: Annotated[str, Field(pattern=r"^[0-9]{6}$")]


class PinLoginRequest(BaseModel):
    """간편 핀 로그인 요청."""

    device_id: Uuid
    pin: Annotated[str, Field(pattern=r"^[0-9]{6}$")]


class TokenRefreshRequest(BaseModel):
    """토큰 갱신 요청."""

    device_id: Uuid
    refresh_token: Annotated[str, Field(min_length=1)]


class TokenResponse(BaseModel):
    """토큰 응답."""

    access_token: str
    access_token_expires_in: int
    refresh_token: str
    token_type: Literal["Bearer"] = "Bearer"


class PinSetupResponse(TokenResponse):
    """핀 설정 응답(토큰 + 첫 로그인 완료)."""

    first_login_completed: bool


class ConsentDocument(BaseModel):
    """동의 판 한 건."""

    consent_type: ConsentType
    version: str
    title: str
    summary: str
    document_url: str | None = None


class ConsentDocumentResponse(BaseModel):
    """현재 동의 문서 응답(가입 뒤 받는 동의 · 위치 동의 화면용)."""

    consent_type: ConsentType
    version: str
    title: str
    summary: str
    document_url: str | None = None
    effective_at: datetime


class MyPreparedProfile(BaseModel):
    """자녀가 준비한 본인 정보(배우자 정보 없음)."""

    appellation: str
    couple_nickname: str
    age_band: AgeBand
    walking_pace: WalkingPaceOption
    walking_pace_description: str


class ConsentFormResponse(BaseModel):
    """동의 화면 응답."""

    consent_documents: list[ConsentDocument]
    my_profile: MyPreparedProfile


class ConsentDecisionItem(BaseModel):
    """동의 한 건."""

    consent_type: ConsentType
    version: Annotated[str, Field(min_length=1, max_length=20)]
    agreed: StrictBool


class ProfileCorrection(BaseModel):
    """고칠 항목."""

    couple_nickname: Nickname | None = None
    age_band: AgeBand | None = None
    walking_pace: WalkingPaceOption | None = None


class ConsentSubmitRequest(BaseModel):
    """동의 · 본인 정보 확인 제출."""

    decision: Literal["AGREE", "DECLINE"]
    consents: list[ConsentDecisionItem] = Field(default_factory=list)
    profile_confirmation: Literal["CONFIRMED", "CORRECT"] | None = None
    corrections: ProfileCorrection | None = None


class ConsentSubmitResponse(BaseModel):
    """동의 제출 응답."""

    result: Literal["CONSENTED", "DELETED"]
    next_step: Literal["PIN_SETUP", "START_OVER"]


class ConnectedDevice(BaseModel):
    """연결된 휴대폰."""

    device_id: str
    owner_appellation: str
    model: str | None = None
    connected_at: datetime
    last_seen_at: datetime | None = None


class DisconnectableDeviceListResponse(BaseModel):
    """끊을 수 있는 휴대폰 목록."""

    devices: list[ConnectedDevice]


class DeviceDisconnectResponse(BaseModel):
    """기기 끊기 응답."""

    device_id: str
    status: Literal["DISCONNECTED"]
    revoked_at: datetime


class ChildLinkParent(BaseModel):
    """링크 화면 부모님 한 분(호칭 · 요청 상태만)."""

    parent_id: str
    appellation: str
    request_status: Literal["NONE", "PENDING", "ACCEPTED", "REJECTED"]


class ChildLinkViewResponse(BaseModel):
    """자녀 링크 화면 응답."""

    parents: list[ChildLinkParent]


class ChildDeviceVerificationRequest(BaseModel):
    """자녀 번호 재확인 요청."""

    verification_code: Annotated[str, Field(pattern=r"^[0-9]{4,8}$")]


class ChildDeviceVerificationResponse(BaseModel):
    """자녀 번호 재확인 응답."""

    verified: bool


class ChildConnectionRequest(BaseModel):
    """자녀 연결 요청."""

    parent_ids: list[Uuid] = Field(min_length=1, max_length=2)
    child_name: Annotated[str, Field(min_length=1, max_length=20)]
    child_appellation: Annotated[str, Field(min_length=1, max_length=10)]


class ChildConnectionRequestItem(BaseModel):
    """부모님별 요청 결과."""

    request_id: str
    parent_id: str
    status: Literal["PENDING"]


class ChildConnectionRequestResponse(BaseModel):
    """자녀 연결 요청 응답."""

    requests: list[ChildConnectionRequestItem]


class ChildConnectionResultItem(BaseModel):
    """부모님별 연결 결과."""

    parent_appellation: str
    status: Literal["CONNECTED", "NOT_CONNECTED", "WAITING"]


class ChildConnectionResultResponse(BaseModel):
    """연결 결과 응답."""

    results: list[ChildConnectionResultItem]


class ChildLinkReissueRequest(BaseModel):
    """새 링크 요청."""

    child_phone_number: PhoneNumber


class ConnectionRequestItem(BaseModel):
    """부모님 앞 대기 요청."""

    request_id: str
    child_name: str
    child_appellation: str
    requested_at: datetime


class ConnectionRequestListResponse(BaseModel):
    """부모님 앞 대기 요청 목록."""

    requests: list[ConnectionRequestItem]


class ConnectionResponseRequest(BaseModel):
    """수락 · 거절 요청."""

    accept: StrictBool


class ConnectionResponseResult(BaseModel):
    """수락 · 거절 응답."""

    request_id: str
    status: Literal["ACCEPTED", "REJECTED"]
    visibility_all_off: bool | None = None


class VisibilityItemState(BaseModel):
    """공개 항목 한 칸."""

    item: VisibilityItem
    enabled: bool


class ChildVisibilitySetting(BaseModel):
    """자녀별 공개 설정."""

    child_id: str
    child_name: str
    child_appellation: str
    items: list[VisibilityItemState]


class VisibilitySettingsResponse(BaseModel):
    """공개 설정 응답."""

    children: list[ChildVisibilitySetting]
    always_hidden_notice: list[str]


class VisibilitySettingUpdateRequest(BaseModel):
    """공개 항목 켜고 끄기."""

    child_id: Uuid
    item: VisibilityItem
    enabled: StrictBool


class RegionUpdateRequest(BaseModel):
    """추천 지역 변경 요청."""

    region_code: RegionCode


class RegionUpdateResponse(BaseModel):
    """추천 지역 변경 응답."""

    region_code: str
    profile_version: int


class ConsentHistoryItem(BaseModel):
    """동의 내역 한 건."""

    consent_type: ConsentType
    version: str
    status: Literal["AGREED", "WITHDRAWN"]
    changed_at: datetime


class MyInfoResponse(BaseModel):
    """내 정보 응답(배우자 정보 · 체력 코드 · 전화번호 원문 없음)."""

    appellation: str
    age_band: AgeBand | None
    walking_pace_description: str
    devices: list[ConnectedDevice]
    consents: list[ConsentHistoryItem]


class RightsRequestSubmitRequest(BaseModel):
    """권리 요청 접수."""

    request_type: RightsRequestType
    memo: Annotated[str, Field(max_length=200)] | None = None


class RightsRequestSubmitResponse(BaseModel):
    """권리 요청 접수 응답."""

    request_id: str
    received_at: datetime
    due_date: date


class RightsRequestSummary(BaseModel):
    """운영자 목록 한 줄."""

    request_id: str
    request_type: RightsRequestType
    requester_appellation: str
    requester_phone_masked: str
    memo: str | None = None
    received_at: datetime
    due_date: date
    deadline_flag: Literal["NORMAL", "IMMINENT", "OVERDUE"]
    status: RightsRequestStatus


class RightsRequestListResponse(BaseModel):
    """운영자 권리 요청 목록."""

    requests: list[RightsRequestSummary]


class RightsResolutionRequest(BaseModel):
    """처리 결과 등록."""

    identity_verified: StrictBool
    resolution_note: Annotated[str, Field(min_length=1, max_length=500)]
    corrections: ProfileCorrection | None = None


class RightsResolutionResponse(BaseModel):
    """처리 결과 응답."""

    request_id: str
    status: RightsRequestStatus
    completed_at: datetime


class OperatorLocalLoginRequest(BaseModel):
    """운영자 로컬 로그인."""

    operator_id: Annotated[str, Field(min_length=1, max_length=64)]
    access_code: Annotated[str, Field(min_length=8, max_length=128)]


class OperatorTokenResponse(BaseModel):
    """운영자 토큰 응답."""

    access_token: str
    access_token_expires_in: int
    token_type: Literal["Bearer"] = "Bearer"
    operator_id: str
    roles: list[OperatorRole]


class WalkingConditionResponse(BaseModel):
    """S-1 걷기 조건 응답."""

    pseudonym_id: str
    consent_status: CoupleConsentStatus
    weaker_fitness_level: FitnessLevel | None = None
    age_band: AgeBand | None = None
    region_code: str | None = None
    profile_version: int


class PushTarget(BaseModel):
    """알림 주소."""

    device_id: str
    platform: Platform
    push_token: str


class ChildVisibilityGrant(BaseModel):
    """자녀 공개 허용(자녀 내부 번호만)."""

    child_id: str
    enabled_items: list[VisibilityItem]


class MemberNotificationTarget(BaseModel):
    """부모님 한 분 알림 대상."""

    person_id: str
    devices: list[PushTarget]
    child_visibility: list[ChildVisibilityGrant]


class NotificationTargetResponse(BaseModel):
    """S-3 알림 대상 응답."""

    pseudonym_id: str
    members: list[MemberNotificationTarget]


class OutingFinishedEvent(BaseModel):
    """구독 사건 E-5 OutingFinished(필요한 칸만 읽음)."""

    event_id: str
    event_type: Literal["OutingFinished"]
    couple_id: str
    completed_to_end: bool = False
    rest_count: int = 0
    outing_date: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
