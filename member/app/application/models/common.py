"""회원 서비스 공통 규약: 오류 예외, 오류 응답, API 진입점 설정."""
from datetime import datetime

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """오류 상세 한 건(필드 이름과 사유)."""

    field: str
    reason: str


class MemberError(Exception):
    """계층 공통 오류. 오류 코드 · 메시지 · HTTP 상태와 선택 정보(남은 횟수 · 풀리는 시각 · 재시도 초)를 담음."""

    def __init__(self, code: str, message: str, status_code: int = 400, *,
                 details: list[ErrorDetail] | None = None, remaining_attempts: int | None = None,
                 unlock_at: datetime | None = None, retry_after_seconds: int | None = None):
        super().__init__(message)
        self.code, self.message, self.status_code = code, message, status_code
        self.details = details or []
        self.remaining_attempts = remaining_attempts
        self.unlock_at = unlock_at
        self.retry_after_seconds = retry_after_seconds


class ErrorResponse(BaseModel):
    """모든 오류 응답의 공통 모양(code · message · details · trace_id + 회원 전용 선택 칸)."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    trace_id: str | None = None
    remaining_attempts: int | None = None
    unlock_at: datetime | None = None


class ApiConfig(BaseModel):
    """API 진입점 설정. bootstrap이 환경변수에서 읽어 presentation에 전달함."""

    cors_allowed_origins: list[str] = Field(default_factory=list)  # 허용 Origin 목록, 비어 있으면 CORS 미허용
    log_level: str = "INFO"
    service_name: str = "member"
    service_version: str = "0.1.0"
    operator_local_login_enabled: bool = False


def invalid_input(message: str, details: list[ErrorDetail] | None = None) -> MemberError:
    """400 INVALID_INPUT 오류를 만듦."""
    return MemberError("INVALID_INPUT", message, 400, details=details)


def not_found(message: str) -> MemberError:
    """404 NOT_FOUND 오류를 만듦."""
    return MemberError("NOT_FOUND", message, 404)


def conflict(code: str, message: str) -> MemberError:
    """409 상태 충돌 오류를 만듦."""
    return MemberError(code, message, 409)


def unauthorized(code: str, message: str) -> MemberError:
    """401 인증 실패 오류를 만듦."""
    return MemberError(code, message, 401)


def forbidden(message: str) -> MemberError:
    """403 FORBIDDEN 오류를 만듦."""
    return MemberError("FORBIDDEN", message, 403)


def locked(unlock_at: datetime | None) -> MemberError:
    """423 LOCKED 오류를 만듦."""
    return MemberError("LOCKED", "잠시 잠겼어요. 풀리는 시각 뒤에 다시 해 주세요", 423, unlock_at=unlock_at)
