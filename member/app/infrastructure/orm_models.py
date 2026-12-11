"""회원 서비스 SQLAlchemy 테이블 매핑(docs/design/database/member-schema.md 15개 표 + 설정 표)."""
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import CHAR, JSON, BigInteger, Date, DateTime, Integer, LargeBinary, String
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

ASCII_UUID = CHAR(36)


class UtcDateTime(TypeDecorator[datetime]):
    """UTC 시각을 DATETIME(6)에 저장하고 읽을 때 tz 포함 UTC로 되돌리는 타입."""

    impl = DateTime(timezone=False)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """저장 전 UTC로 바꾸고 tz를 뗌(DB는 UTC 고정)."""
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("시각은 tz를 포함해야 함")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """읽은 시각에 UTC tz를 붙임."""
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    """ORM 매핑 기반 클래스. Alembic 메타데이터 기준임."""


def _ts() -> Any:
    return UtcDateTime()


class ChildRow(Base):
    """child 표."""

    __tablename__ = "child"
    child_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary(255))
    phone_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    phone_consented_at: Mapped[datetime] = mapped_column(_ts())
    parents_notified_at: Mapped[datetime] = mapped_column(_ts())
    name_enc: Mapped[bytes | None] = mapped_column(LargeBinary(255), nullable=True)
    appellation: Mapped[str | None] = mapped_column(String(10), nullable=True)


class CoupleRow(Base):
    """couple 표."""

    __tablename__ = "couple"
    couple_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    pseudonym_id: Mapped[str] = mapped_column(String(64), unique=True)
    nickname: Mapped[str] = mapped_column(String(10))
    region_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    profile_version: Mapped[int] = mapped_column(Integer, default=0)
    consent_version: Mapped[int] = mapped_column(Integer, default=0)
    registered_by_child_id: Mapped[str] = mapped_column(ASCII_UUID)
    created_at: Mapped[datetime] = mapped_column(_ts())


class PersonRow(Base):
    """person 표."""

    __tablename__ = "person"
    person_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    couple_id: Mapped[str | None] = mapped_column(ASCII_UUID, nullable=True)
    registered_by_child_id: Mapped[str] = mapped_column(ASCII_UUID)
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary(255))
    phone_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    appellation: Mapped[str] = mapped_column(String(10))
    age_band_enc: Mapped[bytes | None] = mapped_column(LargeBinary(255), nullable=True)
    walking_pace_enc: Mapped[bytes | None] = mapped_column(LargeBinary(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30))
    registered_at: Mapped[datetime] = mapped_column(_ts())
    delete_scheduled_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    consented_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    first_started_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    day6_notice_sent_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)


class DeviceRow(Base):
    """device 표."""

    __tablename__ = "device"
    device_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    person_id: Mapped[str] = mapped_column(ASCII_UUID)
    platform: Mapped[str] = mapped_column(String(10))
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    push_token: Mapped[str] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(20))
    pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    refresh_token_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    total_failures: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    connected_at: Mapped[datetime] = mapped_column(_ts())
    last_seen_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)


class VerificationCodeRow(Base):
    """verification_code 표."""

    __tablename__ = "verification_code"
    code_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    purpose: Mapped[str] = mapped_column(String(20))
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary(255))
    phone_hash: Mapped[str] = mapped_column(CHAR(64))
    person_id: Mapped[str | None] = mapped_column(ASCII_UUID, nullable=True)
    child_id: Mapped[str | None] = mapped_column(ASCII_UUID, nullable=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    issued_at: Mapped[datetime] = mapped_column(_ts())
    expires_at: Mapped[datetime] = mapped_column(_ts())
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)


class ChildLinkKeyRow(Base):
    """child_link_key 표."""

    __tablename__ = "child_link_key"
    key_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    child_id: Mapped[str] = mapped_column(ASCII_UUID)
    key_hash: Mapped[str] = mapped_column(String(255))
    scopes: Mapped[list[str]] = mapped_column(JSON)
    first_device_marker: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified_device_markers: Mapped[list[str]] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(_ts())
    revoked_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)


class ChildConnectionRow(Base):
    """child_connection 표(pending_marker 생성 칸은 DB가 계산하므로 매핑하지 않음)."""

    __tablename__ = "child_connection"
    request_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    child_id: Mapped[str] = mapped_column(ASCII_UUID)
    parent_id: Mapped[str] = mapped_column(ASCII_UUID)
    parent_appellation: Mapped[str] = mapped_column(String(10))
    child_name_enc: Mapped[bytes] = mapped_column(LargeBinary(255))
    child_appellation: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    requested_at: Mapped[datetime] = mapped_column(_ts())
    responded_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)


class VisibilitySettingRow(Base):
    """visibility_setting 표."""

    __tablename__ = "visibility_setting"
    parent_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    child_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    enabled_items: Mapped[list[str]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(_ts())


class ConsentTermsRow(Base):
    """consent_terms 표."""

    __tablename__ = "consent_terms"
    consent_type: Mapped[str] = mapped_column(String(20), primary_key=True)
    version: Mapped[str] = mapped_column(String(20), primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(String(1000))
    document_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    effective_at: Mapped[datetime] = mapped_column(_ts())


class ConsentRecordRow(Base):
    """consent_record 표(추가 전용)."""

    __tablename__ = "consent_record"
    record_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    person_id: Mapped[str] = mapped_column(ASCII_UUID)
    kind: Mapped[str] = mapped_column(String(30))
    consent_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    child_id: Mapped[str | None] = mapped_column(ASCII_UUID, nullable=True)
    item: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(10))
    recorded_at: Mapped[datetime] = mapped_column(_ts())
    recorded_by_enc: Mapped[bytes] = mapped_column(LargeBinary(255))


class RightsRequestRow(Base):
    """rights_request 표."""

    __tablename__ = "rights_request"
    request_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    person_id: Mapped[str] = mapped_column(ASCII_UUID)
    couple_id: Mapped[str | None] = mapped_column(ASCII_UUID, nullable=True)
    requester_appellation: Mapped[str] = mapped_column(String(10))
    requester_phone_masked: Mapped[str] = mapped_column(String(13))
    request_type: Mapped[str] = mapped_column(String(30))
    memo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(10))
    received_at: Mapped[datetime] = mapped_column(_ts())
    due_date: Mapped[date] = mapped_column(Date)
    resolved_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    resolver_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class AuditLogRow(Base):
    """audit_log 표(추가 전용)."""

    __tablename__ = "audit_log"
    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(_ts())


class SmsLogRow(Base):
    """sms_log 표."""

    __tablename__ = "sms_log"
    log_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    job_event_id: Mapped[str] = mapped_column(ASCII_UUID)
    kind: Mapped[str] = mapped_column(String(30))
    person_id: Mapped[str | None] = mapped_column(ASCII_UUID, nullable=True)
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary(255))
    phone_hash: Mapped[str] = mapped_column(CHAR(64))
    status: Mapped[str] = mapped_column(String(15))
    attempted_at: Mapped[datetime] = mapped_column(_ts())
    failure_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class OutboxRow(Base):
    """outbox 표."""

    __tablename__ = "outbox"
    event_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100))
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
    occurred_at: Mapped[datetime] = mapped_column(_ts())
    channel: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="PENDING")
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ProcessedEventRow(Base):
    """processed_event 표."""

    __tablename__ = "processed_event"
    event_id: Mapped[str] = mapped_column(ASCII_UUID, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100))
    processed_at: Mapped[datetime] = mapped_column(_ts())


class ConfigRow(Base):
    """member_config 표(설정 표, C-11): 정책 숫자 · 문구 틀을 키 · 값으로 보관함."""

    __tablename__ = "member_config"
    config_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    config_value: Mapped[str] = mapped_column(String(2000))
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
