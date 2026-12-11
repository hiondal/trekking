"""코스 서비스 FastAPI 진입점. 요청 변환 · 서비스 호출 · 오류 응답만 담당함."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.application.models import ApiConfig, CourseError, DependencyUnavailableError
from app.application.models.api import HealthResponse
from app.presentation.admin_routes import admin_router
from app.presentation.bundle_routes import bundle_router
from app.presentation.deps import get_services
from app.presentation.internal_routes import internal_router
from app.presentation.parent_routes import parent_router

logger = logging.getLogger(__name__)
REQUEST_ID_HEADER = "X-Request-Id"
REQUEST_ID_LENGTH = 16  # 요청 번호 길이(trace_id 예시와 같은 16자리)
GENERIC_MESSAGE = "잠시 뒤 다시 해 주세요"
INVALID_MESSAGE = "요청 내용을 다시 확인해 주세요"
HTTP_STATUS_CODES = {401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}


def _error_body(
    code: str, message: str, trace_id: str | None, details: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details or [], "trace_id": trace_id}


def _trace_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def create_app(service: object | None = None, config: ApiConfig | None = None) -> FastAPI:
    """FastAPI 앱을 생성함.

    인자: service(CourseServices 모양)를 주입하면 그대로 쓰고, 없으면 첫 업무 요청 때 bootstrap으로 조립함.
    반환값: 경로 · CORS · 요청 번호 · 오류 처리기가 등록된 FastAPI 앱임.
    """
    if config is None:
        from app.bootstrap import load_api_config  # 지연 import: 주입 시 환경변수를 읽지 않음

        config = load_api_config()
    logging.basicConfig(level=config.log_level)

    app = FastAPI(title="course-service", version=config.service_version)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_allowed_origins,  # CORS_ALLOWED_ORIGINS, 하드코딩 금지
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.state.config = config
    app.state.injected_services = service  # None이면 get_services가 첫 업무 요청 때 조립함

    @app.middleware("http")
    async def request_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """요청 번호(X-Request-Id)를 받거나 새로 만들어 응답 · 오류 본문에 전파함."""
        request.state.request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex[:REQUEST_ID_LENGTH]
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response

    @app.exception_handler(CourseError)
    async def handle_course_error(request: Request, error: CourseError) -> JSONResponse:
        body = _error_body(error.code, error.message, _trace_id(request), error.details)
        body.update(error.extra)
        return JSONResponse(status_code=error.status_code, content=body)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path")), "reason": e["type"]}
            for e in error.errors()
        ]
        return JSONResponse(
            status_code=400, content=_error_body("INVALID_REQUEST", INVALID_MESSAGE, _trace_id(request), details)
        )

    @app.exception_handler(DependencyUnavailableError)
    async def handle_dependency_error(request: Request, error: DependencyUnavailableError) -> JSONResponse:
        logger.warning("바깥 의존 실패: %s", error)
        return JSONResponse(
            status_code=503, content=_error_body("DEPENDENCY_UNAVAILABLE", GENERIC_MESSAGE, _trace_id(request))
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
        code = HTTP_STATUS_CODES.get(error.status_code, "HTTP_ERROR")
        return JSONResponse(
            status_code=error.status_code, content=_error_body(code, str(error.detail), _trace_id(request))
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.exception("처리하지 못한 오류")
        return JSONResponse(status_code=500, content=_error_body("INTERNAL_ERROR", GENERIC_MESSAGE, _trace_id(request)))

    @app.get("/health", response_model=HealthResponse, tags=["Health"], operation_id="getHealth")
    def health() -> HealthResponse:
        """기동 확인용 헬스체크. 백킹서비스 연결 여부는 확인하지 않음."""
        return HealthResponse(service=config.service_name, version=config.service_version, checked_at=datetime.now(UTC))

    @app.get("/ready", tags=["Health"], operation_id="getReadiness")
    def ready(request: Request) -> JSONResponse:
        """준비 확인: course_db와 구독 대기열 연결(바깥 공공 서비스는 확인하지 않음). 실패면 503."""
        result = get_services(request).ops.readiness()
        return JSONResponse(
            status_code=200 if result.status == "READY" else 503, content=result.model_dump(mode="json")
        )

    app.include_router(parent_router)
    app.include_router(admin_router)
    app.include_router(internal_router)
    if config.bundle_static_enabled:
        app.include_router(bundle_router)

    return app
