"""코스 서비스 도메인 열거형. 값 이름은 API 계약 · DB CHECK 값과 같음."""

from enum import StrEnum


class Season(StrEnum):
    """계절(표준시간 잰 계절 · 문장 조합 키)."""

    SPRING = "SPRING"
    SUMMER = "SUMMER"
    AUTUMN = "AUTUMN"
    WINTER = "WINTER"


class WeatherBand(StrEnum):
    """날씨 구간(E-4 · 문장 조합 키)."""

    MILD = "MILD"
    HOT = "HOT"
    COLD = "COLD"
    RAINY = "RAINY"
    WINDY = "WINDY"


class WarningType(StrEnum):
    """기상 특보 종류(폭우 · 강풍 · 폭염)."""

    HEAVY_RAIN = "HEAVY_RAIN"
    STRONG_WIND = "STRONG_WIND"
    HEAT_WAVE = "HEAT_WAVE"


class ControlStatus(StrEnum):
    """코스 통제 상태."""

    CONTROLLED = "CONTROLLED"
    NOT_CONTROLLED = "NOT_CONTROLLED"
    UNVERIFIABLE = "UNVERIFIABLE"


class ControlSourceType(StrEnum):
    """통제 정보 출처 종류."""

    FOREST_FIRE_RESTRICTION = "FOREST_FIRE_RESTRICTION"
    NATIONAL_PARK_TRAIL = "NATIONAL_PARK_TRAIL"
    LOCAL_TRAIL_CLOSURE = "LOCAL_TRAIL_CLOSURE"


class CheckMethod(StrEnum):
    """통제 확인 방법(자동 수집 · 운영자 수기)."""

    AUTO = "AUTO"
    MANUAL = "MANUAL"


class ShelterType(StrEnum):
    """쉼터 종류."""

    TOILET = "TOILET"
    BENCH = "BENCH"
    SHADE = "SHADE"
    TEAHOUSE = "TEAHOUSE"


class ShelterAvailability(StrEnum):
    """쉼터 이용 상태."""

    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    UNCONFIRMED = "UNCONFIRMED"


class ShelterCheckStatus(StrEnum):
    """쉼터 확인 기한 상태(6개월 기한 관리)."""

    CONFIRMED = "CONFIRMED"
    RECHECKING = "RECHECKING"
    RECHECKED = "RECHECKED"


class SentenceType(StrEnum):
    """이유 문장 종류."""

    AI = "AI"
    TEMPLATE = "TEMPLATE"
    COMPARISON_TEMPLATE = "COMPARISON_TEMPLATE"


class TemplateReason(StrEnum):
    """문장 틀로 대체한 까닭(E-9 9값)."""

    VALIDATION_LENGTH = "VALIDATION_LENGTH"
    VALIDATION_NUMBER = "VALIDATION_NUMBER"
    VALIDATION_FORBIDDEN_WORD = "VALIDATION_FORBIDDEN_WORD"
    VALIDATION_FACILITY_NAME = "VALIDATION_FACILITY_NAME"
    GENERATION_FAILED = "GENERATION_FAILED"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    COST_LIMIT = "COST_LIMIT"
    NO_EVIDENCE = "NO_EVIDENCE"
    CITATION_FAILED = "CITATION_FAILED"


class VerificationStatus(StrEnum):
    """수치 확인 여부(NFR-D05 미확인 표시)."""

    CONFIRMED = "CONFIRMED"
    UNCONFIRMED = "UNCONFIRMED"


class SlopeLevel(StrEnum):
    """오르막 · 계단 정도."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNCONFIRMED = "UNCONFIRMED"


class FitnessLevel(StrEnum):
    """체력 단계(회원 S-1 전달 코드). LOW가 가장 보수적인 단계."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ReportType(StrEnum):
    """쉼터 현장 제보 종류."""

    LOCKED = "LOCKED"
    GONE = "GONE"


class OrderSource(StrEnum):
    """메인 카드 순서 출처."""

    AI_VIEW = "AI_VIEW"
    RULE_FALLBACK = "RULE_FALLBACK"


class FallbackReason(StrEnum):
    """규칙 순서로 대체한 까닭."""

    VIEW_MISSING = "VIEW_MISSING"
    VIEW_STALE = "VIEW_STALE"
    CANDIDATE_VERSION_OLD = "CANDIDATE_VERSION_OLD"
    MEMBER_UNAVAILABLE = "MEMBER_UNAVAILABLE"


class WeatherStatus(StrEnum):
    """메인 날씨 안내 상태."""

    FRESH = "FRESH"
    CACHED = "CACHED"
    UNAVAILABLE = "UNAVAILABLE"
    EXPIRED = "EXPIRED"


class DeficiencyReason(StrEnum):
    """코스 등록 검사 탈락 사유."""

    REST_INTERVAL_OVER_40 = "REST_INTERVAL_OVER_40"
    STANDARD_TIME_MISSING = "STANDARD_TIME_MISSING"
    ACCESS_PATH_MISSING = "ACCESS_PATH_MISSING"
    CHECKER_OR_DATE_MISSING = "CHECKER_OR_DATE_MISSING"
    DUPLICATE_NAME_NEEDS_DISTINCTION = "DUPLICATE_NAME_NEEDS_DISTINCTION"
    CONTROL_SOURCES_EMPTY = "CONTROL_SOURCES_EMPTY"
    GPX_INVALID = "GPX_INVALID"
    PHOTO_NOT_UPLOADED = "PHOTO_NOT_UPLOADED"


class BlockReason(StrEnum):
    """출발 막음 까닭(S-2)."""

    CONTROLLED = "CONTROLLED"
    CONTROL_UNVERIFIABLE = "CONTROL_UNVERIFIABLE"
    CONTROL_INFO_STALE = "CONTROL_INFO_STALE"


class CourseChangeReason(StrEnum):
    """안쪽 사건 CourseChanged의 까닭."""

    REGISTERED = "REGISTERED"
    CONTROL_STATUS = "CONTROL_STATUS"
    SHELTER_RECHECK = "SHELTER_RECHECK"


class OutboxChannel(StrEnum):
    """아웃박스 경로(브로커 발행 · 안쪽 처리)."""

    SERVICE_EVENT = "SERVICE_EVENT"
    INNER_EVENT = "INNER_EVENT"
    DELIVERY_JOB = "DELIVERY_JOB"


class WithdrawalType(StrEnum):
    """E-2 철회 종류."""

    WITHDRAWAL = "WITHDRAWAL"
    DELETION = "DELETION"
    PROCESSING_SUSPENSION = "PROCESSING_SUSPENSION"
    FITNESS_CONSENT_WITHDRAWAL = "FITNESS_CONSENT_WITHDRAWAL"
    OPTIONAL_CONSENT_WITHDRAWAL = "OPTIONAL_CONSENT_WITHDRAWAL"
    LOCATION_CONSENT_WITHDRAWAL = "LOCATION_CONSENT_WITHDRAWAL"
