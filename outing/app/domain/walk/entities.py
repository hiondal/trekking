"""걷기 묶음 엔티티 · 값 객체."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.domain.entities import MeasuredRecord
from app.domain.walk.enums import (
    AlertStatus,
    AlertTarget,
    AuditKind,
    DepartureCheck,
    FinishType,
    NotificationType,
    OutingStatus,
    ParticipantStatus,
    ScheduleKind,
    ScheduleStatus,
)


@dataclass
class Participant:
    """나들이 참여자(부부 한 분)."""

    outing_id: str
    person_id: str
    status: ParticipantStatus
    device_tokens: list[str] = field(default_factory=list)
    child_visibility: dict[str, list[str]] = field(default_factory=dict)
    location_consent_version: str | None = None
    permissions_granted: bool = False
    location_visible_to_partner: bool = False
    ready_at: datetime | None = None
    last_activity_at: datetime | None = None
    collection_stopped_at: datetime | None = None
    consent_withdrawn_at: datetime | None = None
    finish_request_id: str | None = None
    finish_type: FinishType | None = None
    finished_at: datetime | None = None
    measured: MeasuredRecord = field(default_factory=MeasuredRecord)
    location_notice_seen: bool = False
    memory_map_consented_at: datetime | None = None


@dataclass
class Outing:
    """나들이(부부가 함께 걷는 한 번)."""

    outing_id: str
    couple_id: str
    pseudonym_id: str
    course_id: str
    course_name: str | None
    bundle_version: int
    start_request_id: str
    status: OutingStatus
    pacesetter_person_id: str
    departure_check: DepartureCheck
    weather_warning: bool
    config_version: int
    policy: dict[str, Any]
    requested_at: datetime
    started_at: datetime | None = None
    ended_at: datetime | None = None
    last_correction_at: datetime | None = None
    starter_person_id: str | None = None
    participants: list[Participant] = field(default_factory=list)

    def participant(self, person_id: str) -> Participant | None:
        """사람 번호로 참여자를 찾음."""
        for item in self.participants:
            if item.person_id == person_id:
                return item
        return None

    def partner_of(self, person_id: str) -> Participant | None:
        """배우자 참여자를 찾음."""
        for item in self.participants:
            if item.person_id != person_id:
                return item
        return None

    def policy_int(self, key: str) -> int:
        """시작 때 고정한 설정 값을 정수로 읽음."""
        return int(self.policy[key])


@dataclass(frozen=True)
class PauseWindow:
    """위치 수집 멈춤 구간."""

    paused_at: datetime
    resumed_at: datetime | None

    def covers(self, moment: datetime) -> bool:
        """시각이 멈춤 구간 안인지 판정."""
        return self.paused_at <= moment and (self.resumed_at is None or moment < self.resumed_at)


@dataclass(frozen=True)
class Rest:
    """쉼 한 번."""

    rest_id: str
    outing_id: str
    person_id: str
    rest_stop_id: str
    started_at: datetime


@dataclass
class RestAlert:
    """쉬어가자 알림."""

    alert_id: str
    outing_id: str
    rest_stop_id: str
    target: AlertTarget
    status: AlertStatus
    decided_at: datetime
    acknowledged_at: datetime | None = None
    resent_at: datetime | None = None


@dataclass(frozen=True)
class RestSignal:
    """'우리 쉼' 신호(누른 사람 · 까닭 없음)."""

    signal_id: str
    outing_id: str
    pressed_at: datetime
    recorded_at: datetime


@dataclass(frozen=True)
class ScheduleJob:
    """DB 예약 한 건."""

    job_id: str
    kind: ScheduleKind
    outing_id: str
    due_at: datetime
    person_id: str | None = None
    ref_id: str | None = None
    status: ScheduleStatus = ScheduleStatus.PENDING
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PushMessage:
    """한 사람에게 보낼 푸시 한 건(아웃박스 DELIVERY_JOB 실림)."""

    notification_id: str
    outing_id: str
    recipient_person_id: str
    notification_type: NotificationType
    message: str
    device_tokens: tuple[str, ...]
    silent: bool = False
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StoredLocationPoint:
    """저장된 위치 점(복호화한 좌표)."""

    person_id: str
    outing_id: str
    seq: int
    recorded_at: datetime
    lat: float
    lng: float
    accuracy_meters: float
    active: bool = True
    excluded_from_judgement: bool = False


@dataclass(frozen=True)
class IncomingLocationPoint:
    """휴대폰이 보낸 위치 점."""

    seq: int
    recorded_at: datetime
    lat: float
    lng: float
    accuracy_meters: float
    active: bool = True


@dataclass(frozen=True)
class LocationAuditEntry:
    """위치정보 확인자료 한 줄(좌표 없음)."""

    occurred_at: datetime
    person_id: str
    kind: AuditKind
    outing_id: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    withdrawn_mark: bool = False


@dataclass(frozen=True)
class AdminActionEntry:
    """운영자 조작 기록 한 줄."""

    acted_at: datetime
    operator_id: str
    request_type: str
    rights_request_id: str
    target_person_id: str | None = None
    target_outing_id: str | None = None
    base_date: date | None = None


@dataclass(frozen=True)
class FinishOutcome:
    """참여자 마침 · 중단 뒤 나들이 닫힘 판정."""

    closed: bool
    outing_status: OutingStatus
    completed_to_end: bool


@dataclass(frozen=True)
class CorrectionDecision:
    """떨어짐 보정 위치 전달 판정."""

    needed: bool
    distance_meters: float | None
    reason: str
