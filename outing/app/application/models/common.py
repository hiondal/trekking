"""나들이 서비스 공통 규약: 오류 예외, 오류 응답, 인증 클레임, 아웃박스 · 설정 모델."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class OutingError(Exception):
    """계층 공통 오류. 오류 코드 · 메시지 · HTTP 상태 · 상세를 함께 담음."""

    def __init__(self, code: str, message: str, status_code: int = 400, details: list["ErrorDetail"] | None = None):
        super().__init__(message)
        self.code, self.message, self.status_code = code, message, status_code
        self.details = details or []


class DependencyUnavailableError(Exception):
    """바깥 의존(DB 제외 서비스 · 대기열 · 저장소) 일시 불가. 서비스가 폴백 또는 503으로 바꿈."""


class MalformedMessageError(ValueError):
    """대기열 메시지의 필수 칸이 없거나 모양이 틀림. 다시 받아도 같으므로 삭제하지 않고 거절(재전달 한도 뒤 DLQ)."""


class ErrorDetail(BaseModel):
    """오류 상세 한 건(필드 이름과 사유)."""

    field: str
    reason: str


class ErrorResponse(BaseModel):
    """모든 오류 응답의 공통 모양(code · message · details · trace_id)."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    trace_id: str | None = None


class RecordedResponse(BaseModel):
    """기록 여부 응답."""

    recorded: bool


class ApiConfig(BaseModel):
    """API 진입점 설정. bootstrap이 환경변수에서 읽어 presentation에 전달함."""

    cors_allowed_origins: list[str] = Field(default_factory=list)
    log_level: str = "INFO"
    service_name: str = "outing"
    service_version: str = "0.1.0"
    auth_mode: str = "local_jwt"


def not_found() -> OutingError:
    """없는 나들이 · 다른 부부 나들이 공통 404."""
    return OutingError("OUTING_NOT_FOUND", "나들이를 찾을 수 없어요", 404)


def forbidden(message: str = "이 나들이에 참여하지 않으셨어요") -> OutingError:
    """권한 없음 403."""
    return OutingError("FORBIDDEN", message, 403)


def unavailable(message: str = "잠시 뒤 다시 눌러 주세요") -> OutingError:
    """일시 불가 503."""
    return OutingError("TEMPORARILY_UNAVAILABLE", message, 503)


def invalid(field_name: str, reason: str) -> OutingError:
    """요청 값 검증 실패 400."""
    return OutingError(
        "INVALID_REQUEST", "요청 값을 확인해 주세요", 400, [ErrorDetail(field=field_name, reason=reason)]
    )


def unauthorized() -> OutingError:
    """토큰 없음 · 만료 · 서명 불일치 401."""
    return OutingError("UNAUTHORIZED", "다시 로그인해 주세요", 401)


@dataclass(frozen=True)
class ParentClaims:
    """부모님 접근 토큰 클레임(sub · couple_id · device_id)."""

    person_id: str
    couple_id: str
    device_id: str | None = None


@dataclass(frozen=True)
class ChildLinkClaims:
    """자녀 링크 열쇠 클레임(자녀 번호 · 부부 번호 · 수락한 부모님 목록)."""

    child_id: str
    couple_id: str
    accepted_parent_ids: tuple[str, ...] = ()
    key_id: str | None = None


@dataclass(frozen=True)
class AdminClaims:
    """운영자 토큰 클레임(운영자 번호 · 역할 목록)."""

    operator_id: str
    roles: tuple[str, ...] = ()


class OutboxChannel(StrEnum):
    """아웃박스 채널."""

    SERVICE_EVENT = "SERVICE_EVENT"
    INNER_EVENT = "INNER_EVENT"
    DELIVERY_JOB = "DELIVERY_JOB"


class OutboxStatus(StrEnum):
    """아웃박스 상태."""

    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


@dataclass(frozen=True)
class OutboxRecord:
    """아웃박스 한 줄(사건 봉투 + 실림)."""

    event_id: str
    event_type: str
    channel: OutboxChannel
    occurred_at: datetime
    payload: dict[str, Any]
    schema_version: int = 1
    status: OutboxStatus = OutboxStatus.PENDING
    attempt_count: int = 0

    def envelope(self) -> dict[str, Any]:
        """발행용 봉투(event_id · event_type · schema_version · occurred_at) + 실림."""
        body: dict[str, Any] = {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "schema_version": self.schema_version,
            "occurred_at": self.occurred_at.isoformat().replace("+00:00", "Z"),
        }
        body.update(self.payload)
        return body


@dataclass(frozen=True)
class ConfigSnapshot:
    """설정 표 스냅숏(판 번호 + 값)."""

    version: int
    values: dict[str, Any] = field(default_factory=dict)

    def int_value(self, key: str) -> int:
        """정수 설정 값."""
        return int(self.values[key])

    def value(self, key: str) -> Any:
        """원래 모양 설정 값."""
        return self.values[key]


@dataclass(frozen=True)
class RetentionPolicy:
    """표준 보관 기간 정리 기준(일)."""

    outbox_sent_days: int
    outbox_failed_days: int
    processed_event_days: int
    schedule_closed_days: int
