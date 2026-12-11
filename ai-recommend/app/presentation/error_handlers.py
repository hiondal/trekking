"""error_handlers: X-Request-Id 머리 · ErrorResponse 오류 본문(4개 서비스 공통 모양)."""
import logging
import re
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from app.application.models import AiRecommendError, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def request_id_of(request: Request) -> str:
    """이번 요청의 추적 번호(미들웨어가 정한 값)."""
    return str(getattr(request.state, "request_id", "")) or new_request_id()


def new_request_id() -> str:
    """서비스가 만드는 추적 번호."""
    return f"req_{uuid.uuid4().hex[:24]}"


def _error(request: Request, status_code: int, code: str, message: str,
           details: list[ErrorDetail] | None = None) -> JSONResponse:
    trace_id = request_id_of(request)
    body = ErrorResponse(code=code, message=message, details=details or None, trace_id=trace_id)
    # 500 처리기는 미들웨어 바깥에서 돌 수 있어 머리를 여기서도 실음
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json", exclude_none=True),
                        headers={REQUEST_ID_HEADER: trace_id})


def install(app: FastAPI) -> None:
    """미들웨어와 오류 처리기를 앱에 붙임."""

    @app.middleware("http")
    async def request_id_middleware(request: Request,
                                    call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """요청 머리 값(형식이 맞을 때)을 그대로 쓰고, 없으면 만들어 모든 응답에 실음."""
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        request.state.request_id = incoming if _REQUEST_ID.match(incoming) else new_request_id()
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response

    @app.exception_handler(AiRecommendError)
    async def service_error(request: Request, error: AiRecommendError) -> JSONResponse:
        """계층 공통 오류 → 코드 · 상태 그대로. 5xx만 오류 로그."""
        if error.status_code >= 500:
            logger.error("요청 처리 실패 code=%s trace_id=%s", error.code, request_id_of(request))
        return _error(request, error.status_code, error.code, error.message, error.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        """요청 형식 오류 → 400 INVALID_RECOMPUTE_TARGET(칸 이름 · 사유만, 입력 값은 싣지 않음)."""
        details = [ErrorDetail(field=".".join(str(part) for part in item.get("loc", ())[1:]) or "body",
                               reason=str(item.get("type", "invalid")))
                   for item in error.errors()]
        return _error(request, 400, "INVALID_RECOMPUTE_TARGET", "요청 형식이 올바르지 않음", details)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
        """예상 못 한 오류 → 500 INTERNAL_ERROR(내부 내용은 응답에 싣지 않음)."""
        logger.exception("예상 못 한 오류 trace_id=%s", request_id_of(request))
        return _error(request, 500, "INTERNAL_ERROR", "내부 오류가 발생함")
