"""회원 도메인 엔티티. 저장소가 복호화한 평문 값을 담는 순수 데이터 객체임(전화번호 원문은 프로세스 안에서만 사용)."""
from dataclasses import dataclass, field
from datetime import date, datetime

from app.domain.enums import (
    AgeBand,
    CodePurpose,
    ConnectionStatus,
    ConsentRecordKind,
    ConsentRecordStatus,
    ConsentType,
    CoupleStatus,
    DeviceStatus,
    PersonStatus,
    Platform,
    RightsRequestStatus,
    RightsRequestType,
    SmsDeliveryStatus,
    SmsKind,
    VisibilityItem,
    WalkingPaceOption,
)


@dataclass
class Child:
    """자녀(대리등록 · 연결 요청 주체)."""

    child_id: str
    phone_number: str
    phone_consented_at: datetime
    parents_notified_at: datetime
    name: str | None = None
    appellation: str | None = None


@dataclass
class Couple:
    """부부."""

    couple_id: str
    pseudonym_id: str
    nickname: str
    region_code: str | None
    status: CoupleStatus
    registered_by_child_id: str
    created_at: datetime
    profile_version: int = 0
    consent_version: int = 0


@dataclass
class Person:
    """부모님 한 분."""

    person_id: str
    registered_by_child_id: str
    phone_number: str
    appellation: str
    status: PersonStatus
    registered_at: datetime
    couple_id: str | None = None
    age_band: AgeBand | None = None
    walking_pace: WalkingPaceOption | None = None
    delete_scheduled_at: datetime | None = None
    consented_at: datetime | None = None
    first_started_at: datetime | None = None
    day6_notice_sent_at: datetime | None = None


@dataclass
class Device:
    """부모님 휴대폰."""

    device_id: str
    person_id: str
    platform: Platform
    push_token: str
    status: DeviceStatus
    connected_at: datetime
    model: str | None = None
    app_version: str | None = None
    pin_hash: str | None = None
    refresh_token_hash: str | None = None
    consecutive_failures: int = 0
    total_failures: int = 0
    locked_until: datetime | None = None
    last_seen_at: datetime | None = None


@dataclass
class VerificationCode:
    """확인번호 · 시작번호 기록(번호는 해시만)."""

    code_id: str
    purpose: CodePurpose
    phone_number: str
    code_hash: str
    issued_at: datetime
    expires_at: datetime
    person_id: str | None = None
    child_id: str | None = None
    failed_count: int = 0
    locked_until: datetime | None = None
    used_at: datetime | None = None
    revoked_at: datetime | None = None


@dataclass
class ChildLinkKey:
    """자녀 링크 열쇠(Valet Key) 기록."""

    key_id: str
    child_id: str
    key_hash: str
    scopes: list[str]
    expires_at: datetime
    first_device_marker: str | None = None
    verified_device_markers: list[str] = field(default_factory=list)
    revoked_at: datetime | None = None


@dataclass
class ChildConnection:
    """자녀 → 부모님 연결 요청."""

    request_id: str
    child_id: str
    parent_id: str
    parent_appellation: str
    child_name: str
    child_appellation: str
    status: ConnectionStatus
    requested_at: datetime
    responded_at: datetime | None = None


@dataclass
class VisibilitySetting:
    """부모님 → 자녀 공개 설정."""

    parent_id: str
    child_id: str
    enabled_items: list[VisibilityItem]
    updated_at: datetime


@dataclass
class ConsentTerms:
    """동의 판(약관)."""

    consent_type: ConsentType
    version: str
    title: str
    summary: str
    effective_at: datetime
    document_url: str | None = None


@dataclass
class ConsentRecord:
    """동의 기록(추가 전용)."""

    record_id: str
    person_id: str
    kind: ConsentRecordKind
    status: ConsentRecordStatus
    recorded_at: datetime
    recorded_by: str
    consent_type: ConsentType | None = None
    version: str | None = None
    child_id: str | None = None
    item: VisibilityItem | None = None


@dataclass
class RightsRequest:
    """권리 요청."""

    request_id: str
    person_id: str
    couple_id: str | None
    requester_appellation: str
    requester_phone_masked: str
    request_type: RightsRequestType
    status: RightsRequestStatus
    received_at: datetime
    due_date: date
    memo: str | None = None
    resolved_at: datetime | None = None
    resolver_id: str | None = None
    resolution_note: str | None = None


@dataclass
class AuditEntry:
    """감사 기록 한 줄(전화번호 원문 금지)."""

    actor_id: str
    actor_role: str
    action: str
    target_id: str
    occurred_at: datetime
    reason: str | None = None


@dataclass
class SmsLogEntry:
    """문자 발송 기록."""

    log_id: str
    job_event_id: str
    kind: SmsKind
    phone_number: str
    status: SmsDeliveryStatus
    attempted_at: datetime
    person_id: str | None = None
    failure_reason: str | None = None
