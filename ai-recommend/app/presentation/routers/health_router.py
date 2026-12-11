"""HealthRouter: /health(프로세스만) · /ready(자기 DB · 재계산 대기열)."""
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.application.models import HealthResponse, ReadinessResponse


def build_health_router(get_services: Callable[[], Any]) -> APIRouter:
    """상태 확인 라우터. get_services는 첫 /ready 때 서비스 묶음을 조립해 돌려줌."""
    router = APIRouter(tags=["Health"])

    @router.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """프로세스 응답 가능 여부만(DB · 대기열 · LLM 확인 없음)."""
        return HealthResponse(service="ai-recommend", version=os.getenv("APP_VERSION", "1.0.0"),
                              checked_at=datetime.now(UTC))

    @router.get("/ready", response_model=ReadinessResponse,
                responses={503: {"model": ReadinessResponse, "description": "준비 안 됨"}})
    def ready() -> JSONResponse:
        """DB · 재계산 대기열 연결 확인. 하나라도 DOWN이면 503(LLM 상태는 보지 않음)."""
        result: ReadinessResponse = get_services().ops.check_readiness()
        status = 200 if result.status == "READY" else 503
        return JSONResponse(status_code=status, content=result.model_dump(mode="json"))

    return router
