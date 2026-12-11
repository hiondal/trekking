"""InternalRouter: /internal/recompute(ai.recompute) · /internal/metrics(ai.metrics.read). 내부망 전용."""
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse

from app.application.models import (
    ErrorResponse,
    MetricsResponse,
    RecomputeAcceptedResponse,
    RecomputeRequest,
    ServiceClaims,
)
from app.presentation.error_handlers import request_id_of

SCOPE_RECOMPUTE = "ai.recompute"
SCOPE_METRICS = "ai.metrics.read"
_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (400, 401, 403, 500, 503)}


def build_internal_router(get_services: Callable[[], Any]) -> APIRouter:
    """내부 운영 라우터. 토큰 확인은 본문 확인보다 먼저 함(토큰 없으면 본문과 무관하게 401)."""
    router = APIRouter(prefix="/internal", tags=["InternalOps"])

    def require(scope: str) -> Callable[..., ServiceClaims]:
        def check(authorization: Annotated[str | None, Header()] = None) -> ServiceClaims:
            return get_services().token_verifier.verify(authorization, scope)
        return check

    @router.post("/recompute", status_code=202, response_model=RecomputeAcceptedResponse, responses=_ERRORS)
    def request_recompute(body: RecomputeRequest, request: Request,
                          claims: Annotated[ServiceClaims, Depends(require(SCOPE_RECOMPUTE))]) -> JSONResponse:
        """지역 · 부부 단위 재계산 작업을 대기열에 넣고 바로 202로 답함."""
        accepted: RecomputeAcceptedResponse = get_services().intake.request_recompute(body, request_id_of(request))
        return JSONResponse(status_code=202, content=accepted.model_dump(mode="json"))

    @router.get("/metrics", response_model=MetricsResponse, responses=_ERRORS)
    def metrics(claims: Annotated[ServiceClaims, Depends(require(SCOPE_METRICS))]) -> MetricsResponse:
        """LLM 사용량 · 차단기 · 문장 통계 · 대기열 지표(LLM 호출 없음)."""
        return get_services().ops.collect_metrics()

    return router
