"""코스 서비스 DTO 묶음(공통 규약 · API 요청 응답 · 포트 기록)."""

from app.application.models.common import (
    ApiConfig,
    CourseError,
    DependencyUnavailableError,
    ErrorDetail,
    ErrorResponse,
    GpxInvalidError,
    UnsupportedSchemaError,
)

__all__ = [
    "ApiConfig",
    "CourseError",
    "DependencyUnavailableError",
    "ErrorDetail",
    "ErrorResponse",
    "GpxInvalidError",
    "UnsupportedSchemaError",
]
