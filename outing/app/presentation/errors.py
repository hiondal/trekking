"""오류 응답 변환: 모든 오류를 ErrorResponse(code · message · details · trace_id)로 통일함."""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.application.models.common import DependencyUnavailableError, ErrorDetail, ErrorResponse, OutingError

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"


def trace_id_of(request: Request) -> str:
    """요청 추적 번호(미들웨어가 정함)."""
    return str(getattr(request.state, "trace_id", ""))


def error_json(request: Request, status_code: int, code: str, message: str, details: list[ErrorDetail]) -> JSONResponse:
    """ErrorResponse JSON."""
    body = ErrorResponse(code=code, message=message, details=details, trace_id=trace_id_of(request))
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def register_error_handlers(app: FastAPI) -> None:
    """예외 처리기 · 요청 번호 미들웨어 등록."""

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        """들어온 X-Request-Id를 쓰고 없으면 새로 만들어 응답에도 실음."""
        request.state.trace_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.trace_id
        return response

    @app.exception_handler(OutingError)
    async def handle_outing_error(request: Request, exc: OutingError) -> JSONResponse:
        """업무 오류."""
        return error_json(request, exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(DependencyUnavailableError)
    async def handle_unavailable(request: Request, exc: DependencyUnavailableError) -> JSONResponse:
        """바깥 의존 일시 불가는 503."""
        logger.warning("dependency unavailable: %s", exc)
        return error_json(request, 503, "TEMPORARILY_UNAVAILABLE", "잠시 뒤 다시 눌러 주세요", [])

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        """요청 형식 오류는 400 INVALID_REQUEST(규격 기준)."""
        details = [
            ErrorDetail(field=".".join(str(part) for part in err["loc"] if part != "body"), reason=str(err["type"]))
            for err in exc.errors()
        ]
        return error_json(request, 400, "INVALID_REQUEST", "요청 값을 확인해 주세요", details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """없는 경로 · 허용 안 되는 방식."""
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "REQUEST_REJECTED")
        return error_json(request, exc.status_code, code, "요청을 처리할 수 없어요", [])

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        """예상 못 한 오류(내부 내용은 응답에 싣지 않고 로그에만 남김)."""
        logger.exception("unhandled error trace_id=%s", trace_id_of(request))
        return error_json(request, 500, "INTERNAL_ERROR", "잠시 뒤 다시 시도해 주세요", [])
