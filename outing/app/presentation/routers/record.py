"""기록 라우터: 결과 · 후기 · 사진 · 세 가지 질문 · 코스 좋아요 · 추억 · 포인트 · 쉼 응원."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.application.container import ServiceContainer
from app.application.models.cheerpoint import PointHistoryResponse, RestCheerResponse
from app.application.models.common import ParentClaims
from app.application.models.record import (
    MemoryDetailResponse,
    MemoryRouteResponse,
    MemorySummaryResponse,
    PhotoRegisterRequest,
    PhotoRegisterResponse,
    PhotoUploadKeyRequest,
    PhotoUploadKeyResponse,
    ReviewUpsertRequest,
    SurveyAnswerRequest,
    SurveyAnswerResponse,
)
from app.presentation.auth import parent_claims, services
from app.presentation.routers.common import OpaqueIdPath, OutingIdPath, respond

router = APIRouter(tags=["record"])
Claims = Annotated[ParentClaims, Depends(parent_claims)]
Services = Annotated[ServiceContainer, Depends(services)]


@router.get("/outings/{outing_id}/result", operation_id="getOutingResult")
def get_result(outing_id: OutingIdPath, claims: Claims, svc: Services) -> JSONResponse:
    """나들이 결과(기록이 있으면 200, 아직이면 202 + 다시 확인 안내)."""
    code, result = svc.record_query.result(claims, outing_id)
    response = respond(code, result)
    retry_after = getattr(result, "retry_after_seconds", None)
    if code == 202 and retry_after is not None:
        response.headers["Retry-After"] = str(retry_after)
    return response


@router.put("/outings/{outing_id}/reviews/me", operation_id="upsertMyReview")
def upsert_review(outing_id: OutingIdPath, body: ReviewUpsertRequest, claims: Claims, svc: Services) -> JSONResponse:
    """내 후기 남기기 · 고치기(처음 201, 고침 200)."""
    code, result = svc.review.upsert(claims, outing_id, body)
    return respond(code, result)


@router.post(
    "/outings/{outing_id}/photos/upload-keys", response_model=PhotoUploadKeyResponse, operation_id="issuePhotoUploadKey"
)
def issue_upload_key(
    outing_id: OutingIdPath, body: PhotoUploadKeyRequest, claims: Claims, svc: Services
) -> PhotoUploadKeyResponse:
    """사진 올리기 열쇠(미리 서명 주소) 발급."""
    return svc.photo.issue_upload_key(claims, outing_id, body)


@router.post(
    "/outings/{outing_id}/photos", status_code=201, response_model=PhotoRegisterResponse, operation_id="registerPhoto"
)
def register_photo(
    outing_id: OutingIdPath, body: PhotoRegisterRequest, claims: Claims, svc: Services
) -> PhotoRegisterResponse:
    """올린 사진 등록."""
    return svc.photo.register(claims, outing_id, body)


@router.post(
    "/outings/{outing_id}/survey-answers",
    status_code=201,
    response_model=SurveyAnswerResponse,
    operation_id="submitSurveyAnswer",
)
def submit_survey(
    outing_id: OutingIdPath, body: SurveyAnswerRequest, claims: Claims, svc: Services
) -> SurveyAnswerResponse:
    """세 가지 질문 답하기."""
    return svc.survey.submit(claims, outing_id, body)


@router.get("/memories", response_model=MemorySummaryResponse, operation_id="getMemorySummary")
def memory_summary(
    claims: Claims, svc: Services, limit: Annotated[int, Query(ge=1, le=20)] = 5
) -> MemorySummaryResponse:
    """추억 요약 카드(최근 나들이)."""
    return svc.memory_query.summary(claims, limit)


@router.get("/memories/{outing_id}", response_model=MemoryDetailResponse, operation_id="getMemoryDetail")
def memory_detail(outing_id: OutingIdPath, claims: Claims, svc: Services) -> MemoryDetailResponse:
    """추억 상세."""
    return svc.memory_query.detail(claims, outing_id)


@router.get("/memories/{outing_id}/route", response_model=MemoryRouteResponse, operation_id="getMemoryRoute")
def memory_route(outing_id: OutingIdPath, claims: Claims, svc: Services) -> MemoryRouteResponse:
    """추억 지도 경로."""
    return svc.memory_query.route(claims, outing_id)


@router.post("/outings/{outing_id}/likes", operation_id="likeCourse")
def like_course(outing_id: OutingIdPath, claims: Claims, svc: Services) -> JSONResponse:
    """코스 좋아요(처음 201, 이미 눌렀으면 200)."""
    code, result = svc.like.like(claims, outing_id)
    return respond(code, result)


@router.get(
    "/outings/{outing_id}/rests/{rest_id}/cheers", response_model=RestCheerResponse, operation_id="getRestCheer"
)
def rest_cheer(outing_id: OutingIdPath, rest_id: OpaqueIdPath, claims: Claims, svc: Services) -> RestCheerResponse:
    """쉼에서 열린 응원 조회."""
    return svc.cheer_query.rest_cheer(claims, outing_id, rest_id)


@router.get("/points/history", response_model=PointHistoryResponse, operation_id="getPointHistory")
def point_history(
    claims: Claims,
    svc: Services,
    page: Annotated[int, Query(ge=0)] = 0,
    size: Annotated[int, Query(ge=1, le=50)] = 20,
    outing_id: Annotated[UUID | None, Query(description="이력을 조회할 나들이 번호")] = None,
) -> PointHistoryResponse:
    """포인트 적립 이력. 나들이 번호로 범위를 좁힐 수 있음."""
    return svc.cheer_query.history(claims, page, size, str(outing_id) if outing_id is not None else None)
