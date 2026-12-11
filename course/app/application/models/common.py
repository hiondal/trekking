"""코스 서비스 공통 규약: 오류 예외, 오류 응답, API 진입점 설정."""

from typing import Any

from pydantic import BaseModel, Field


class CourseError(Exception):
    """계층 공통 업무 오류. 오류 코드 · 화면 문구 · HTTP 상태를 함께 담음.

    인자: details는 ErrorDetail 모양 dict 목록, extra는 응답 본문에 더할 칸(예: 등록 검사 deficiencies).
    """

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, str]] | None = None,
        extra: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code, self.message, self.status_code = code, message, status_code
        self.details = details or []
        self.extra = extra or {}


class DependencyUnavailableError(Exception):
    """바깥 의존(회원 · 기상청 · 저장소 · 브로커)이 응답하지 않거나 실패함. 호출 쪽이 폴백을 정함."""


class UnsupportedSchemaError(Exception):
    """처리할 수 없는 사건 형식 판(schema_version). 구독 작업자는 확인(ack)하지 않고 다시 받게 둠."""


class GpxInvalidError(Exception):
    """경로 파일(GPX)을 해석할 수 없음. 등록 검사의 GPX_INVALID 사유가 됨."""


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


class ApiConfig(BaseModel):
    """API 진입점 설정. bootstrap이 환경변수에서 읽어 presentation에 전달함."""

    cors_allowed_origins: list[str] = Field(default_factory=list)  # 허용 Origin 목록, 비어 있으면 CORS 미허용
    log_level: str = "INFO"
    service_name: str = "course"  # /health 응답 서비스 이름
    service_version: str = "0.1.0"  # /health 응답 판
    auth_mode: str = "local_jwt"  # AUTH_MODE: local_jwt(토큰 직접 검증) · gateway_claims(클레임 머리 읽기)
    bundle_static_enabled: bool = (
        False  # BUNDLE_STATIC_ENABLED: 로컬만 /bundles/** 정적 파일을 서비스가 직접 내어 줌(G-1)
    )
