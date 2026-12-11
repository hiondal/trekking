"""운영자 경로: 사진 올리기 열쇠 · 코스 등록 · 통제 확인 · 쉼터 재확인."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import ValidationError

from app.application.models.api import (
    ControlCheckRequest,
    ControlCheckResponse,
    ControlStatusOverviewResponse,
    CourseRegistrationRequest,
    CourseRegistrationResponse,
    CourseValidationErrorResponse,
    PhotoUploadKeyRequest,
    PhotoUploadKeyResponse,
    ShelterRecheckListResponse,
    ShelterRecheckRequest,
    ShelterRecheckResponse,
)
from app.application.models.common import CourseError, ErrorResponse
from app.application.models.records import OperatorClaims
from app.presentation.auth import operator_claims
from app.presentation.deps import get_services
from app.presentation.parent_routes import CourseId, ShelterId

Operator = Annotated[OperatorClaims, Depends(operator_claims)]
INVALID_MESSAGE = "요청 내용을 다시 확인해 주세요"
READ_CHUNK_BYTES = 1024 * 1024  # 경로 파일을 한 번에 읽는 크기

admin_router = APIRouter(prefix="/admin", tags=["Admin"])


@admin_router.post("/photos/upload-keys", response_model=PhotoUploadKeyResponse, operation_id="issuePhotoUploadKeys")
def issue_photo_upload_keys(request: Request, operator: Operator, body: PhotoUploadKeyRequest) -> Any:
    """사진 올리기 열쇠(파일 하나 범위 · 짧은 기한 서명 주소) 발급."""
    return get_services(request).photos.issue_upload_keys(body.file_count, body.content_type)


@admin_router.post(
    "/courses",
    response_model=CourseRegistrationResponse,
    status_code=201,
    responses={413: {"model": ErrorResponse}, 422: {"model": CourseValidationErrorResponse}},
    operation_id="registerCourse",
)
def register_course(
    request: Request, operator: Operator, payload: Annotated[str, Form()], gpx_file: Annotated[UploadFile, File()]
) -> Any:
    """시범 코스 등록(경로 파일 + 코스 정보 JSON). 검사 탈락은 422 + deficiencies."""
    services = get_services(request)
    try:
        parsed = CourseRegistrationRequest.model_validate_json(payload)
    except ValidationError as exc:
        details = [{"field": ".".join(str(p) for p in e["loc"]), "reason": e["type"]} for e in exc.errors()]
        raise CourseError("INVALID_REQUEST", INVALID_MESSAGE, 400, details) from exc
    limit = services.registration.max_gpx_bytes()
    data = gpx_file.file.read(limit + 1)  # 한도보다 1바이트만 더 읽어 초과 여부를 알림(큰 파일을 통째로 읽지 않음)
    return services.registration.register(operator, parsed, data)


@admin_router.post(
    "/courses/{course_id}/control-checks", response_model=ControlCheckResponse, operation_id="registerControlCheck"
)
def register_control_check(request: Request, operator: Operator, course_id: CourseId, body: ControlCheckRequest) -> Any:
    """운영자 수기 통제 확인 등록(공식 공지 주소 필수)."""
    return get_services(request).control.register_manual_check(operator, course_id, body)


@admin_router.get(
    "/control-status", response_model=ControlStatusOverviewResponse, operation_id="getControlStatusOverview"
)
def get_control_status_overview(request: Request, operator: Operator) -> Any:
    """통제 정보 현황(출처별 마지막 성공 · 코스별 상태)."""
    return get_services(request).control.overview()


@admin_router.get(
    "/shelters/recheck-list", response_model=ShelterRecheckListResponse, operation_id="getShelterRecheckList"
)
def get_shelter_recheck_list(request: Request, operator: Operator) -> Any:
    """쉼터 재확인 목록(제보 맨 위, 확인 기한 지난 순)."""
    return get_services(request).shelter_check.recheck_list()


@admin_router.post(
    "/shelters/{shelter_id}/rechecks", response_model=ShelterRecheckResponse, operation_id="registerShelterRecheck"
)
def register_shelter_recheck(
    request: Request, operator: Operator, shelter_id: ShelterId, body: ShelterRecheckRequest
) -> Any:
    """쉼터 현장 재확인 등록(사진 필수, 상태는 운영자 확인 뒤에만 바뀜)."""
    return get_services(request).shelter_check.recheck(operator, shelter_id, body)
