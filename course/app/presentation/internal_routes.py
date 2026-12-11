"""내부 경로(서비스 토큰): 함께 걷기 출발 가능 여부 확인(S-2)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.application.models.api import DepartureCheckResponse
from app.application.models.records import ServiceClaims
from app.presentation.auth import departure_caller
from app.presentation.deps import get_services
from app.presentation.parent_routes import CourseId

internal_router = APIRouter(prefix="/internal", tags=["Internal"])


@internal_router.get(
    "/courses/{course_id}/departure-check", response_model=DepartureCheckResponse, operation_id="checkDeparture"
)
def check_departure(
    request: Request,
    caller: Annotated[ServiceClaims, Depends(departure_caller)],
    course_id: CourseId,
    bundle_version: Annotated[int, Query(ge=0, description="휴대폰이 가진 코스 묶음 판 번호(없으면 0)")],
) -> Any:
    """출발 가능 여부(통제 · 확인 기한 · 특보). 저장값만 읽고 바깥을 부르지 않음."""
    return get_services(request).departure.check(course_id, bundle_version)
