"""부모님 경로: 메인 추천 · 코스 상세 · 담기 · 이용권 관심 · 쉼터 제보."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Request

from app.application.models.api import (
    CourseDetailResponse,
    PassInterestRequest,
    PassInterestResponse,
    RecommendationResponse,
    SaveCourseRequest,
    SaveCourseResponse,
    SavedCourseListResponse,
    ShelterReportRequest,
    ShelterReportResponse,
)
from app.application.models.records import ParentClaims
from app.presentation.auth import parent_claims
from app.presentation.deps import get_services

UUID_PATTERN = r"^[0-9a-fA-F-]{36}$"  # 코스 · 쉼터 번호 형식(UUID)
CourseId = Annotated[str, Path(pattern=UUID_PATTERN, description="코스 ID")]
ShelterId = Annotated[str, Path(pattern=UUID_PATTERN, description="쉼터 ID")]
Parent = Annotated[ParentClaims, Depends(parent_claims)]

parent_router = APIRouter(tags=["Course"])


@parent_router.get(
    "/courses/recommendations", response_model=RecommendationResponse, operation_id="getMainRecommendations"
)
def get_main_recommendations(request: Request, claims: Parent) -> Any:
    """메인 추천 카드(S-1 조건 · 안전 필터 · 날씨 · 사본 또는 규칙 순서)."""
    return get_services(request).recommendations.get_recommendations(claims)


@parent_router.get("/courses/saved", response_model=SavedCourseListResponse, operation_id="getSavedCourses")
def get_saved_courses(request: Request, claims: Parent) -> Any:
    """다음에 갈 길로 담은 코스 목록(통제 상태 변경 알림 포함)."""
    return get_services(request).saved.list_saved(claims)


@parent_router.post("/courses/interests", response_model=PassInterestResponse, operation_id="recordPassInterest")
def record_pass_interest(request: Request, claims: Parent, body: PassInterestRequest) -> Any:
    """이용권 기능 관심 기록(같은 기능 두 번 → 1건)."""
    return get_services(request).interests.record(claims, body.feature_code)


@parent_router.get("/courses/{course_id}", response_model=CourseDetailResponse, operation_id="getCourseDetail")
def get_course_detail(request: Request, claims: Parent, course_id: CourseId) -> Any:
    """코스 상세(확인된 수치 · 쉼터 · 통제 안내 · 출처)."""
    return get_services(request).details.get_detail(claims, course_id)


@parent_router.put("/courses/{course_id}/saved", response_model=SaveCourseResponse, operation_id="saveCourse")
def save_course(request: Request, claims: Parent, course_id: CourseId, body: SaveCourseRequest) -> Any:
    """코스를 다음에 갈 길로 담음(같은 코스는 날짜만 바꿈)."""
    return get_services(request).saved.save(claims, course_id, body.planned_date)


@parent_router.post(
    "/courses/{course_id}/shelters/{shelter_id}/reports",
    response_model=ShelterReportResponse,
    status_code=201,
    operation_id="reportShelter",
)
def report_shelter(
    request: Request, claims: Parent, course_id: CourseId, shelter_id: ShelterId, body: ShelterReportRequest
) -> Any:
    """쉼터 현장 제보(같은 report_id 재전송은 멱등, 부부 번호는 남기지 않음)."""
    return get_services(request).reports.report(course_id, shelter_id, body.report_type, body.report_id)
