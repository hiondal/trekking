"""코스 서비스 도메인 엔티티 · 값 객체. 외부 기술 의존 없음(표준 라이브러리만)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from app.domain.enums import (
    CheckMethod,
    ControlSourceType,
    ControlStatus,
    FitnessLevel,
    ReportType,
    Season,
    SentenceType,
    ShelterAvailability,
    ShelterCheckStatus,
    ShelterType,
    SlopeLevel,
    TemplateReason,
    VerificationStatus,
    WarningType,
    WeatherBand,
)


@dataclass(frozen=True)
class GeoPoint:
    """위도 · 경도 한 점."""

    lat: float
    lng: float


@dataclass(frozen=True)
class Checkpoint:
    """구간 안 중간 지점(누적 표준시간 포함)."""

    name: str
    cumulative_standard_minutes: int
    location: GeoPoint


@dataclass(frozen=True)
class CourseSegment:
    """쉴곳 사이 구간과 표준 이동시간."""

    order: int
    from_point_ref: str
    to_point_ref: str
    standard_minutes: int | None
    measured_by: str | None
    measured_date: date | None
    checkpoints: list[Checkpoint] = field(default_factory=list)


@dataclass(frozen=True)
class AccessPath:
    """코스 밖 시설로 가는 접근로."""

    walk_minutes: int
    distance_m: int | None
    description: str | None
    measured_by: str
    measured_date: date


@dataclass
class Shelter:
    """쉼터 · 화장실 · 벤치 · 그늘 · 찻집."""

    shelter_id: str
    course_id: str
    client_ref: str
    shelter_type: ShelterType
    name: str
    order: int
    location: GeoPoint
    is_off_course: bool
    access_path: AccessPath | None
    availability: ShelterAvailability
    check_status: ShelterCheckStatus
    last_checked_date: date | None
    photo_keys: list[str]
    checked_by: str | None


@dataclass(frozen=True)
class LicenseInfo:
    """공공 정보 출처 · 공공누리 이용 조건."""

    kogl_type: int
    agency_name: str
    dataset_name: str | None
    is_modified: bool


@dataclass
class ControlSource:
    """코스별 통제 정보 출처와 출처별 마지막 성공값."""

    source_type: ControlSourceType
    agency_name: str
    source_ref: str | None
    official_site_url: str | None
    check_method: CheckMethod
    is_controlled: bool | None
    last_success_at: datetime | None


@dataclass
class Course:
    """코스 모델(공공 정보 + 운영자 확인 값). 묶음 · 상세 · 추천의 원본."""

    course_id: str
    course_name: str
    distinguishing_name: str | None
    region_code: str
    route_points: list[GeoPoint]
    start: GeoPoint
    distance_km: float | None
    distance_verification: VerificationStatus
    ascent_level: SlopeLevel
    stair_level: SlopeLevel
    photo_keys: list[str]
    control_status: ControlStatus
    control_status_checked_at: datetime | None
    control_status_changed_at: datetime | None
    like_count: int
    bundle_version: int
    checked_by: str
    checked_date: date
    measured_season: Season
    segments: list[CourseSegment] = field(default_factory=list)
    shelters: list[Shelter] = field(default_factory=list)
    licenses: list[LicenseInfo] = field(default_factory=list)
    control_sources: list[ControlSource] = field(default_factory=list)


@dataclass(frozen=True)
class WeatherSnapshot:
    """지역 날씨 저장값(Cache-Aside)."""

    region_code: str
    weather_band: WeatherBand
    season: Season
    has_severe_warning: bool
    warning_types: list[WarningType]
    base_time: datetime
    saved_at: datetime


@dataclass(frozen=True)
class WeatherReading:
    """기상청 원문을 변환한 값(구간 판정 전 수치)."""

    base_time: datetime
    max_temperature_c: float | None
    min_temperature_c: float | None
    max_precip_probability: int | None
    has_precipitation: bool
    max_wind_speed_ms: float | None
    warning_types: list[WarningType]


@dataclass(frozen=True)
class WalkingCondition:
    """회원 S-1 응답에서 코스가 쓰는 걷기 조건(이름 · 전화번호 없음)."""

    pseudonym_id: str | None
    consent_status: str
    weaker_fitness_level: FitnessLevel | None
    age_band: str | None
    region_code: str | None
    profile_version: int


@dataclass(frozen=True)
class SentenceKey:
    """이유 문장 조합 키(코스 · 날씨 구간 · 단계 · 계절)."""

    course_id: str
    weather_band: WeatherBand
    stage: int
    season: Season


@dataclass(frozen=True)
class RankedEntry:
    """AI 추천 사본 순위 한 줄."""

    rank: int
    course_id: str
    score: float
    sentence_key: SentenceKey
    sentence_type: SentenceType


@dataclass(frozen=True)
class RecommendationView:
    """AI 추천 결과 사본(가명 번호 · 지역당 1개)."""

    pseudonym_id: str
    region_code: str
    computed_at: datetime
    candidate_version: int
    weight_version: str
    entries: list[RankedEntry]


@dataclass(frozen=True)
class ReasonSentence:
    """이유 문장 사본(조합 키당 1개)."""

    key: SentenceKey
    sentence: str | None
    sentence_type: SentenceType
    template_reason: TemplateReason | None
    generated_at: datetime


@dataclass(frozen=True)
class SavedCourse:
    """부부가 담은 코스."""

    couple_id: str
    course_id: str
    planned_date: date | None
    saved_at: datetime


@dataclass(frozen=True)
class ReportGroup:
    """쉼터 현장 제보 묶음(부부 번호 없음)."""

    report_group_id: str
    shelter_id: str
    report_type: ReportType
    report_count: int
    first_reported_at: datetime
    last_reported_at: datetime
    resolved_at: datetime | None
