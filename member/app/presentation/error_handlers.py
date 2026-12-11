"""오류 응답 변환: 공통 ErrorResponse 모양 · X-Request-Id(trace_id) · 요청 검증 400/422."""
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.application.models.common import ErrorDetail, ErrorResponse, MemberError

logger = logging.getLogger(__name__)
REQUEST_ID_HEADER = "X-Request-Id"
_BUSINESS_VALIDATION_PATHS = {"/signup/couple-profile"}  # 빠진 항목은 400이 아니라 422로 칸별 안내(API 명세 422)


def trace_id_of(request: Request) -> str:
    """미들웨어가 정한 추적 번호를 반환함(없으면 새로 만듦)."""
    return getattr(request.state, "trace_id", None) or uuid.uuid4().hex[:16]


def _response(request: Request, status: int, body: ErrorResponse, headers: dict[str, str] | None = None) -> JSONResponse:
    body.trace_id = trace_id_of(request)
    return JSONResponse(status_code=status, content=body.model_dump(mode="json", exclude_none=True),
                        headers={REQUEST_ID_HEADER: body.trace_id, **(headers or {})})


def _details(error: RequestValidationError) -> list[ErrorDetail]:
    details = []
    for item in error.errors():
        location = [str(part) for part in item["loc"] if part not in ("body", "query", "path", "header")]
        details.append(ErrorDetail(field=".".join(location) or "request", reason=_reason(item["type"], item["msg"])))
    return details


def _reason(kind: str, message: str) -> str:
    if kind == "missing":
        return "빠진 항목이에요"
    if kind in ("string_pattern_mismatch", "string_too_short", "string_too_long"):
        return "형식이 맞지 않아요"
    return message


def register_error_handlers(app: FastAPI) -> None:
    """서비스 오류 · 요청 검증 오류 · 예상 못 한 오류 처리기를 등록하고 요청 번호 미들웨어를 붙임."""

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):  # noqa: ANN001, ANN202
        """요청 머리의 X-Request-Id를 쓰고 없으면 새로 만들어 응답 머리에 돌려줌."""
        request.state.trace_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex[:16]
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.trace_id
        return response

    @app.exception_handler(MemberError)
    async def handle_member_error(request: Request, error: MemberError) -> JSONResponse:
        """서비스 오류를 상태 코드와 공통 오류 본문으로 바꿈. 대기 시간이 있으면 Retry-After 머리도 붙임."""
        body = ErrorResponse(code=error.code, message=error.message, details=error.details,
                             remaining_attempts=error.remaining_attempts, unlock_at=error.unlock_at)
        headers = {"Retry-After": str(error.retry_after_seconds)} if error.retry_after_seconds else None
        return _response(request, error.status_code, body, headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, error: RequestValidationError) -> JSONResponse:
        """요청 형식 오류는 400 INVALID_INPUT, 부부 정보 준비의 빠진 항목은 422 VALIDATION_FAILED로 바꿈."""
        details = _details(error)
        only_missing = all(item["type"] == "missing" for item in error.errors())
        if request.url.path in _BUSINESS_VALIDATION_PATHS and only_missing:
            return _response(request, 422, ErrorResponse(code="VALIDATION_FAILED", message="고칠 곳을 확인해 주세요",
                                                         details=details))
        return _response(request, 400, ErrorResponse(code="INVALID_INPUT", message="입력한 내용을 다시 확인해 주세요",
                                                     details=details))

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, error: Exception) -> JSONResponse:
        """예상 못 한 오류는 상세를 숨기고 500 INTERNAL_ERROR로 알림(상세는 로그에만 남김)."""
        logger.exception("처리하지 못한 오류 trace_id=%s", trace_id_of(request), exc_info=error)
        return _response(request, 500, ErrorResponse(code="INTERNAL_ERROR",
                                                    message="잠시 문제가 생겼어요. 조금 뒤 다시 해 주세요"))
