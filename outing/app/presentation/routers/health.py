"""운영 창구: 살아 있음 · 준비 확인(인증 없음)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.application.container import ServiceContainer
from app.application.models.walk import HealthResponse
from app.presentation.auth import services

router = APIRouter(tags=["ops"])


@router.get("/health", response_model=HealthResponse, operation_id="getHealth")
def get_health(svc: ServiceContainer = Depends(services)) -> HealthResponse:
    """프로세스 응답 가능 여부."""
    return svc.health.health()


@router.get("/ready", operation_id="getReadiness")
def get_readiness(svc: ServiceContainer = Depends(services)) -> JSONResponse:
    """DB · 대기열 연결 확인. 하나라도 실패하면 503."""
    result = svc.health.readiness()
    return JSONResponse(status_code=200 if result.status == "READY" else 503, content=result.model_dump(mode="json"))
