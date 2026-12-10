"""회원 도메인 열거형. 저장 값과 API 값이 같도록 문자열 열거형으로 정의함."""
from enum import StrEnum


class AgeBand(StrEnum):
    """연령대 6칸."""

    FIFTIES_EARLY = "FIFTIES_EARLY"
    FIFTIES_MID = "FIFTIES_MID"
    FIFTIES_LATE = "FIFTIES_LATE"
    SIXTIES_EARLY = "SIXTIES_EARLY"
    SIXTIES_MID = "SIXTIES_MID"
    SIXTIES_LATE = "SIXTIES_LATE"


class WalkingPaceOption(StrEnum):
    """걸음 빠르기 3칸(GENTLE=LOW, STEADY=MEDIUM, BRISK=HIGH)."""

    GENTLE = "GENTLE"
    STEADY = "STEADY"
    BRISK = "BRISK"


class FitnessLevel(StrEnum):
    """체력 단계. 서비스 간 전달용 코드이며 화면에는 내보내지 않음."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ConsentType(StrEnum):
    """동의 종류."""

    PERSONAL_INFO = "PERSONAL_INFO"
    FITNESS_INFO = "FITNESS_INFO"
    OPTIONAL = "OPTIONAL"
    LOCATION = "LOCATION"


class CoupleConsentStatus(StrEnum):
    """부부 동의 상태(동의한 사람 수)."""

    NONE = "NONE"
    ONE = "ONE"
    BOTH = "BOTH"


class VisibilityItem(StrEnum):
    """자녀에게 켤 수 있는 공개 항목."""

    CHEER_RECEIVE = "CHEER_RECEIVE"
    OUTING_FINISHED = "OUTING_FINISHED"
    REST_COUNT = "REST_COUNT"


class RightsRequestType(StrEnum):
    """권리 요청 종류 9개."""

    CORRECTION = "CORRECTION"
    DELETION = "DELETION"
    PROCESSING_SUSPENSION = "PROCESSING_SUSPENSION"
    LOCATION_RECORD_DELETION = "LOCATION_RECORD_DELETION"
    OPTIONAL_CONSENT_OFF = "OPTIONAL_CONSENT_OFF"
    LOCATION_CONSENT_WITHDRAWAL = "LOCATION_CONSENT_WITHDRAWAL"
    LOCATION_USAGE_HISTORY = "LOCATION_USAGE_HISTORY"
    MEMORY_MAP_OFF = "MEMORY_MAP_OFF"
    WITHDRAWAL = "WITHDRAWAL"


class RightsRequestStatus(StrEnum):
    """권리 요청 처리 상태."""

    RECEIVED = "RECEIVED"
    COMPLETED = "COMPLETED"


class DeadlineFlag(StrEnum):
    """권리 요청 기한 표시."""

    NORMAL = "NORMAL"
    IMMINENT = "IMMINENT"
    OVERDUE = "OVERDUE"


class WithdrawalType(StrEnum):
    """E-2 철회 종류."""

    WITHDRAWAL = "WITHDRAWAL"
    DELETION = "DELETION"
    PROCESSING_SUSPENSION = "PROCESSING_SUSPENSION"
    FITNESS_CONSENT_WITHDRAWAL = "FITNESS_CONSENT_WITHDRAWAL"
    OPTIONAL_CONSENT_WITHDRAWAL = "OPTIONAL_CONSENT_WITHDRAWAL"
    LOCATION_CONSENT_WITHDRAWAL = "LOCATION_CONSENT_WITHDRAWAL"


class PersonStatus(StrEnum):
    """부모님(사람) 가입 단계."""

    AWAITING_SMS_CONFIRM = "AWAITING_SMS_CONFIRM"
    SMS_CONFIRMED = "SMS_CONFIRMED"
    PROXY_REGISTERED = "PROXY_REGISTERED"
    CONSENTED = "CONSENTED"


class CoupleStatus(StrEnum):
    """부부 상태."""

    PROXY_REGISTERED = "PROXY_REGISTERED"
    ACTIVE = "ACTIVE"


class DeviceStatus(StrEnum):
    """기기 연결 단계."""

    AWAITING_CONSENT = "AWAITING_CONSENT"
    AWAITING_PIN = "AWAITING_PIN"
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"


class Platform(StrEnum):
    """휴대폰 종류."""

    ANDROID = "ANDROID"
    IOS = "IOS"


class CodePurpose(StrEnum):
    """일회용 번호 용도."""

    SMS_CONFIRM = "SMS_CONFIRM"
    START_CODE = "START_CODE"
    CHILD_DEVICE = "CHILD_DEVICE"


class ConnectionStatus(StrEnum):
    """자녀 연결 요청 상태."""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class ConsentRecordKind(StrEnum):
    """동의 기록 종류."""

    TERMS = "TERMS"
    CONNECTION_ACCEPTANCE = "CONNECTION_ACCEPTANCE"
    VISIBILITY = "VISIBILITY"


class ConsentRecordStatus(StrEnum):
    """동의 기록 상태."""

    AGREED = "AGREED"
    WITHDRAWN = "WITHDRAWN"


class SmsKind(StrEnum):
    """문자 종류 9개."""

    VERIFICATION_CODE = "VERIFICATION_CODE"
    START_MESSAGE = "START_MESSAGE"
    CHILD_CONNECTION_GUIDE = "CHILD_CONNECTION_GUIDE"
    CONNECTION_RESULT = "CONNECTION_RESULT"
    LINK_REISSUE = "LINK_REISSUE"
    PARENT_STARTED = "PARENT_STARTED"
    DAY6_NOTICE = "DAY6_NOTICE"
    RIGHTS_RESULT = "RIGHTS_RESULT"
    FINISH_NOTICE = "FINISH_NOTICE"


class SmsDeliveryStatus(StrEnum):
    """문자 발송 결과."""

    PENDING = "PENDING"
    SENT = "SENT"
    NOT_RECEIVED = "NOT_RECEIVED"


class TokenKind(StrEnum):
    """토큰 종류(클레임 typ 값)."""

    PARENT = "parent"
    SETUP = "setup"
    CHILD_LINK = "child_link"
    OPERATOR = "operator"
    SERVICE = "service"
    REFRESH = "refresh"


class OperatorRole(StrEnum):
    """운영자 역할."""

    COURSE_MANAGER = "COURSE_MANAGER"
    RIGHTS_HANDLER = "RIGHTS_HANDLER"


class LinkScope(StrEnum):
    """자녀 링크 열쇠 허용 범위."""

    PROXY_REGISTRATION = "PROXY_REGISTRATION"
    CONNECTION_REQUEST = "CONNECTION_REQUEST"
    CHEER = "CHEER"
