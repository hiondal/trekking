"""걷기 묶음 열거 값."""

from enum import StrEnum


class OutingStatus(StrEnum):
    """나들이 상태."""

    WAITING_PARTNER = "WAITING_PARTNER"
    WAITING_READY = "WAITING_READY"
    IN_PROGRESS = "IN_PROGRESS"
    ENDED = "ENDED"
    STOPPED = "STOPPED"

    @property
    def is_open(self) -> bool:
        """진행 중(참여 대기 포함) 여부."""
        return self in (OutingStatus.WAITING_PARTNER, OutingStatus.WAITING_READY, OutingStatus.IN_PROGRESS)


class ParticipantStatus(StrEnum):
    """참여자 상태."""

    INVITED = "INVITED"
    READY = "READY"
    WALKING = "WALKING"
    CHECKING = "CHECKING"
    FINISHED = "FINISHED"
    STOPPED = "STOPPED"

    @property
    def is_active(self) -> bool:
        """걷는 중(무응답 질문 포함) 여부."""
        return self in (ParticipantStatus.WALKING, ParticipantStatus.CHECKING)

    @property
    def is_closed(self) -> bool:
        """마침 · 중단 여부."""
        return self in (ParticipantStatus.FINISHED, ParticipantStatus.STOPPED)


class FinishType(StrEnum):
    """마침 종류."""

    ARRIVAL = "ARRIVAL"
    MIDWAY = "MIDWAY"
    NO_RESPONSE = "NO_RESPONSE"


class DepartureCheck(StrEnum):
    """출발 가능 확인 결과."""

    CONFIRMED = "CONFIRMED"
    UNVERIFIED = "UNVERIFIED"


class PauseAction(StrEnum):
    """위치 수집 잠깐 멈춤 동작."""

    PAUSE = "PAUSE"
    RESUME = "RESUME"


class AlertTarget(StrEnum):
    """쉬어가자 알림 대상."""

    STRONGER_FIRST = "STRONGER_FIRST"
    BOTH = "BOTH"
    SIMULTANEOUS = "SIMULTANEOUS"


class AlertStatus(StrEnum):
    """쉬어가자 알림 상태."""

    SENT = "SENT"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESENT = "RESENT"


class SignalResult(StrEnum):
    """'우리 쉼' 신호 처리 결과."""

    SENT = "SENT"
    DUPLICATE = "DUPLICATE"
    BUNDLED = "BUNDLED"
    OUTING_CLOSED = "OUTING_CLOSED"


class ScheduleKind(StrEnum):
    """예약 종류."""

    UNCONFIRMED_ALERT = "UNCONFIRMED_ALERT"
    NO_RESPONSE_STOP = "NO_RESPONSE_STOP"
    SURVEY_REMINDER = "SURVEY_REMINDER"
    RETENTION_DELETE = "RETENTION_DELETE"


class ScheduleStatus(StrEnum):
    """예약 상태."""

    PENDING = "PENDING"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class AuditKind(StrEnum):
    """위치정보 확인자료 종류."""

    LOCATION_CONSENT = "LOCATION_CONSENT"
    COLLECTION_START = "COLLECTION_START"
    VISIBLE_TO_PARTNER = "VISIBLE_TO_PARTNER"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    COLLECTION_STOP = "COLLECTION_STOP"
    PROVIDED_TO_PARTNER = "PROVIDED_TO_PARTNER"
    NOTICE_SEEN = "NOTICE_SEEN"
    DESTROYED = "DESTROYED"
    CONSENT_WITHDRAWN = "CONSENT_WITHDRAWN"


class AdminRequestType(StrEnum):
    """운영자 위치 요청 종류."""

    DELETE_LOCATION_HISTORY = "DELETE_LOCATION_HISTORY"
    WITHDRAW_LOCATION_CONSENT = "WITHDRAW_LOCATION_CONSENT"
    DISABLE_MEMORY_MAP = "DISABLE_MEMORY_MAP"
    BULK_DELETE_EXPIRED = "BULK_DELETE_EXPIRED"


class NotificationType(StrEnum):
    """알림 종류(앱 푸시 · 화면 알림 조회 공통)."""

    PARTNER_JOIN_REQUESTED = "PARTNER_JOIN_REQUESTED"
    PARTNER_JOINED = "PARTNER_JOINED"
    OUTING_STARTED = "OUTING_STARTED"
    REST_ALERT = "REST_ALERT"
    REST_ALERT_REMINDER = "REST_ALERT_REMINDER"
    REST_SIGNAL = "REST_SIGNAL"
    REST_CHEER_OPENED = "REST_CHEER_OPENED"
    POSITION_CORRECTED = "POSITION_CORRECTED"
    STILL_WALKING_CHECK = "STILL_WALKING_CHECK"
    OUTING_FINISHED = "OUTING_FINISHED"
    SURVEY_REMINDER = "SURVEY_REMINDER"
    PARTNER_DEVICE_UNREACHABLE = "PARTNER_DEVICE_UNREACHABLE"


FEED_NOTIFICATION_TYPES: tuple[NotificationType, ...] = (
    NotificationType.PARTNER_JOINED,
    NotificationType.OUTING_STARTED,
    NotificationType.REST_ALERT,
    NotificationType.REST_ALERT_REMINDER,
    NotificationType.REST_SIGNAL,
    NotificationType.REST_CHEER_OPENED,
    NotificationType.POSITION_CORRECTED,
    NotificationType.STILL_WALKING_CHECK,
    NotificationType.OUTING_FINISHED,
)
"""화면 알림 조회 창구(listOutingNotifications)에 내보내는 종류(API 열거 값과 같음)."""


class WithdrawalType(StrEnum):
    """회원 동의 철회 · 탈퇴 종류(E-2)."""

    WITHDRAWAL = "WITHDRAWAL"
    DELETION = "DELETION"
    PROCESSING_SUSPENSION = "PROCESSING_SUSPENSION"
    FITNESS_CONSENT_WITHDRAWAL = "FITNESS_CONSENT_WITHDRAWAL"
    OPTIONAL_CONSENT_WITHDRAWAL = "OPTIONAL_CONSENT_WITHDRAWAL"
    LOCATION_CONSENT_WITHDRAWAL = "LOCATION_CONSENT_WITHDRAWAL"
