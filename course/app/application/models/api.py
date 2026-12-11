"""코스 API 요청 · 응답 DTO(course-service-api.yaml 스키마와 같은 이름 · 같은 칸)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.application.models.common import ErrorDetail
from app.domain.enums import (
    BlockReason,
    CheckMethod,
    ControlSourceType,
    ControlStatus,
    DeficiencyReason,
    FallbackReason,
    OrderSource,
    ReportType,
    Season,
    SentenceType,
    ShelterAvailability,
    ShelterCheckStatus,
    ShelterType,
    SlopeLevel,
    VerificationStatus,
    WarningType,
    WeatherBand,
    WeatherStatus,
)

REGION_PATTERN = r"^[A-Z0-9-]{2,32}$"  # 추천 지역 코드 형식(회원 yaml RegionCode와 같음)
FEATURE_PATTERN = r"^[A-Z][A-Z0-9_]{1,49}$"  # 이용권 기능 코드 형식


class HealthResponse(BaseModel):
    """살아 있음 응답."""

    status: Literal["UP"] = "UP"
    service: str
    version: str
    checked_at: datetime


class ReadinessResponse(BaseModel):
    """준비 확인 응답(DB · 구독 대기열)."""

    status: Literal["READY", "NOT_READY"]
    checks: dict[str, str]
    checked_at: datetime


class GeoPointDto(BaseModel):
    """위도 · 경도."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class MeasuredNumber(BaseModel):
    """확인 여부가 붙은 수치. 미확인이면 화면이 '미확인'으로 보임(NFR-D05)."""

    value: float | None
    verification_status: VerificationStatus


class WeatherNotice(BaseModel):
    """메인 날씨 안내."""

    weather_status: WeatherStatus
    weather_band: WeatherBand | None = None
    season: Season | None = None
    base_time: datetime | None = None
    has_severe_warning: bool
    warning_types: list[WarningType] = Field(default_factory=list)
    message: str | None = None


class RecommendationCard(BaseModel):
    """메인 추천 카드 한 장."""

    rank: int = Field(ge=1, le=5)
    course_id: str
    course_name: str
    distinguishing_name: str | None
    photo_url: str | None
    reason_sentence: str = Field(max_length=40)
    sentence_type: SentenceType
    like_count: int = Field(ge=0)


class RecommendationResponse(BaseModel):
    """메인 추천 응답. 누가 약한지 드러내는 말 0건."""

    status: Literal["RECOMMENDED", "REGION_REQUIRED", "NO_MATCHING_COURSE"]
    region_code: str | None = None
    region_name: str | None = None
    order_source: OrderSource | None = None
    fallback_reason: FallbackReason | None = None
    is_default_recommendation: bool
    message: str | None = None
    weather: WeatherNotice | None = None
    cards: list[RecommendationCard] = Field(default_factory=list)


class ConfirmedFacts(BaseModel):
    """확인된 수치 표."""

    shelter_count: int = Field(ge=0)
    average_shelter_interval_minutes: MeasuredNumber
    max_shelter_interval_minutes: MeasuredNumber
    toilet_count: int = Field(ge=0)
    last_checked_date: date | None


class CourseSummary(BaseModel):
    """코스 판단 요약."""

    distance_km: MeasuredNumber
    expected_walk_minutes: MeasuredNumber
    ascent_level: SlopeLevel
    stair_level: SlopeLevel
    reason_sentence: str = Field(max_length=40)
    sentence_type: SentenceType
    confirmed_facts: ConfirmedFacts


class ShelterItem(BaseModel):
    """코스 상세 쉼터 한 줄."""

    shelter_id: str
    shelter_type: ShelterType
    name: str
    order: int = Field(ge=1)
    location: GeoPointDto
    is_off_course: bool
    access_walk_minutes: int | None
    last_checked_date: date | None
    check_status: ShelterCheckStatus
    availability: ShelterAvailability
    photo_urls: list[str] = Field(default_factory=list)
    access_description: str | None


class ControlSourceStatus(BaseModel):
    """통제 출처 한 줄(출처별 마지막 확인 시각 · 공식 사이트)."""

    source_type: ControlSourceType
    agency_name: str
    last_success_at: datetime | None
    official_site_url: str | None
    check_method: CheckMethod


class ControlNotice(BaseModel):
    """통제 안내."""

    control_status: ControlStatus
    status_checked_at: datetime | None
    is_fire_caution_period: bool
    sources: list[ControlSourceStatus]
    message: str


class DataAttribution(BaseModel):
    """출처 · 공공누리 표시."""

    kogl_type: int = Field(ge=1, le=4)
    agency_name: str
    dataset_name: str | None
    is_modified: bool


class PassFeature(BaseModel):
    """이용권 기능 한 줄."""

    feature_code: str = Field(pattern=FEATURE_PATTERN)
    display_name: str


class PassFeatureGuide(BaseModel):
    """이용권 안내 블록(결제 화면 · 결제 정보 0건)."""

    message: str
    features: list[PassFeature]


class CourseDetailResponse(BaseModel):
    """코스 상세 응답."""

    course_id: str
    course_name: str
    distinguishing_name: str | None
    region_code: str
    photo_urls: list[str]
    route_polyline: str
    summary: CourseSummary
    shelters: list[ShelterItem]
    control_notice: ControlNotice
    attributions: list[DataAttribution]
    pass_feature_guide: PassFeatureGuide


class SaveCourseRequest(BaseModel):
    """코스 담기 요청(갈 날짜 선택)."""

    planned_date: date | None = None


class SaveCourseResponse(BaseModel):
    """코스 담기 응답."""

    course_id: str
    planned_date: date | None
    saved_at: datetime


class ControlAlert(BaseModel):
    """담은 뒤 통제 상태 변경 알림."""

    has_alert: bool
    control_status: ControlStatus
    status_changed_at: datetime | None


class SavedCourseItem(BaseModel):
    """담은 코스 한 줄."""

    course_id: str
    course_name: str
    distinguishing_name: str | None
    photo_url: str | None
    planned_date: date | None
    saved_at: datetime
    reason_sentence: str = Field(max_length=40)
    sentence_type: SentenceType
    like_count: int = Field(ge=0)
    control_alert: ControlAlert


class SavedCourseListResponse(BaseModel):
    """담은 코스 목록."""

    items: list[SavedCourseItem]


class PassInterestRequest(BaseModel):
    """이용권 기능 관심 요청."""

    feature_code: str = Field(pattern=FEATURE_PATTERN)


class PassInterestResponse(BaseModel):
    """이용권 기능 관심 응답."""

    feature_code: str
    message: str


class ShelterReportRequest(BaseModel):
    """쉼터 현장 제보 요청(같은 report_id 재전송은 멱등)."""

    report_type: ReportType
    report_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")


class ShelterReportResponse(BaseModel):
    """쉼터 현장 제보 응답."""

    report_id: str
    message: str


class PhotoUploadKeyRequest(BaseModel):
    """사진 올리기 열쇠 요청."""

    file_count: int = Field(ge=1, le=20)
    content_type: Literal["image/jpeg", "image/png"]


class PhotoUploadKey(BaseModel):
    """사진 올리기 열쇠 한 개(파일 하나 범위 · 짧은 기한)."""

    photo_key: str
    upload_url: str
    expires_at: datetime


class PhotoUploadKeyResponse(BaseModel):
    """사진 올리기 열쇠 목록."""

    keys: list[PhotoUploadKey]


class CheckpointInput(BaseModel):
    """구간 안 중간 지점 입력."""

    name: str = Field(min_length=1, max_length=40)
    cumulative_standard_minutes: int = Field(ge=1)
    location: GeoPointDto


class CourseSegmentInput(BaseModel):
    """구간 입력. 표준시간 · 잰 사람 누락은 400이 아니라 등록 검사(422)로 알려 주려고 비워 둘 수 있음."""

    order: int = Field(ge=1)
    from_point_ref: str = Field(min_length=1, max_length=40)
    to_point_ref: str = Field(min_length=1, max_length=40)
    standard_minutes: int | None = Field(default=None, ge=1)
    checkpoints: list[CheckpointInput] = Field(default_factory=list, max_length=2)
    measured_by: str | None = Field(default=None, max_length=50)
    measured_date: date | None = None


class AccessPathInput(BaseModel):
    """코스 밖 시설 접근로 입력."""

    walk_minutes: int = Field(ge=1)
    distance_m: int | None = Field(default=None, ge=1)
    description: str | None = Field(default=None, max_length=200)
    measured_by: str | None = Field(default=None, max_length=50)
    measured_date: date | None = None


class ShelterInput(BaseModel):
    """쉼터 입력."""

    client_ref: str = Field(min_length=1, max_length=40)
    shelter_type: ShelterType
    name: str = Field(min_length=1, max_length=40)
    location: GeoPointDto
    is_off_course: bool
    access_path: AccessPathInput | None = None
    availability: ShelterAvailability
    photo_keys: list[str] = Field(default_factory=list)
    checked_by: str | None = Field(default=None, max_length=50)
    checked_date: date | None = None


class ControlSourceInput(BaseModel):
    """통제 정보 출처 입력."""

    source_type: ControlSourceType
    source_ref: str | None = Field(default=None, max_length=100)
    official_site_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://")


class CourseRegistrationRequest(BaseModel):
    """코스 등록 요청(multipart payload JSON)."""

    course_name: str = Field(min_length=1, max_length=50)
    distinguishing_name: str | None = Field(default=None, max_length=30)
    region_code: str = Field(pattern=REGION_PATTERN)
    segments: list[CourseSegmentInput] = Field(min_length=1)
    shelters: list[ShelterInput]
    photo_keys: list[str]
    checked_by: str | None = Field(default=None, max_length=50)
    checked_date: date | None = None
    measured_season: Season
    control_sources: list[ControlSourceInput]


class CourseRegistrationResponse(BaseModel):
    """코스 등록 응답."""

    course_id: str
    status: Literal["REGISTERED"] = "REGISTERED"


class CourseDeficiency(BaseModel):
    """등록 검사 탈락 한 건."""

    segment_order: int | None
    field: str
    reason: DeficiencyReason
    detail: str | None = None


class CourseValidationErrorResponse(BaseModel):
    """등록 검사 탈락 응답(422)."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    trace_id: str | None = None
    deficiencies: list[CourseDeficiency]


class ControlCheckRequest(BaseModel):
    """운영자 수기 통제 확인 요청."""

    source_type: ControlSourceType
    is_controlled: bool
    checked_at: datetime
    official_notice_url: str = Field(max_length=500, pattern=r"^https?://")


class ControlCheckResponse(BaseModel):
    """수기 통제 확인 응답."""

    course_id: str
    control_status: ControlStatus
    status_changed: bool
    status_changed_at: datetime | None


class SourceFetchStatus(BaseModel):
    """출처별 마지막 성공 상태(운영자 화면 63)."""

    source_type: ControlSourceType
    agency_name: str
    check_method: CheckMethod
    last_success_at: datetime | None
    is_stale: bool


class CourseControlStatusItem(BaseModel):
    """코스별 통제 상태(운영자 화면 63)."""

    course_id: str
    course_name: str
    control_status: ControlStatus
    status_checked_at: datetime | None
    status_changed_at: datetime | None
    sources: list[ControlSourceStatus]


class ControlStatusOverviewResponse(BaseModel):
    """운영자 통제 현황 응답."""

    sources: list[SourceFetchStatus]
    courses: list[CourseControlStatusItem]
    stale_after_hours: int
    checked_at: datetime


class PendingShelterReport(BaseModel):
    """처리 전 제보 묶음."""

    report_group_id: str
    report_type: ReportType
    report_count: int = Field(ge=1)
    first_reported_at: datetime
    last_reported_at: datetime


class ShelterRecheckItem(BaseModel):
    """재확인 목록 한 줄."""

    shelter_id: str
    course_id: str
    course_name: str
    shelter_name: str
    shelter_type: ShelterType
    last_checked_date: date | None
    check_status: ShelterCheckStatus
    overdue_days: int = Field(ge=0)
    pending_reports: list[PendingShelterReport]


class ShelterRecheckListResponse(BaseModel):
    """쉼터 재확인 목록 응답."""

    recent_check_ratio: float = Field(ge=0, le=1)
    target_ratio: float
    checked_on: date | None
    items: list[ShelterRecheckItem]


class ShelterRecheckRequest(BaseModel):
    """쉼터 재확인 등록 요청."""

    checked_date: date
    availability: Literal["AVAILABLE", "UNAVAILABLE"]
    photo_keys: list[str] = Field(min_length=1)
    resolved_report_group_ids: list[str] = Field(default_factory=list)


class ShelterRecheckResponse(BaseModel):
    """쉼터 재확인 응답."""

    shelter_id: str
    check_status: ShelterCheckStatus
    last_checked_date: date
    availability: ShelterAvailability
    resolved_report_count: int = Field(ge=0)


class SourceCheckTime(BaseModel):
    """출처별 마지막 성공 시각(S-2)."""

    source_type: ControlSourceType
    last_success_at: datetime | None


class DepartureCheckResponse(BaseModel):
    """출발 확인 응답(S-2, 저장값만 읽음)."""

    course_id: str
    course_name: str
    distinguishing_name: str | None
    departure_allowed: bool
    block_reason: BlockReason | None
    control_status: ControlStatus
    source_check_times: list[SourceCheckTime]
    current_bundle_version: int
    redownload_recommended: bool
    has_severe_warning: bool
    warning_types: list[WarningType]
    weather_status: Literal["VALID", "UNAVAILABLE"]
    weather_base_time: datetime | None
    has_overdue_shelter: bool


BundleDocument = dict[str, Any]  # 정적 묶음 파일 본문(JSON 객체)
