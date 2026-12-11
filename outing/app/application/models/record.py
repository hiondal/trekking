"""기록 묶음 요청 · 응답 모델."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool

from app.domain.walk.enums import FinishType


class OutingResultResponse(BaseModel):
    """나들이 결과."""

    outing_id: str
    course_id: str
    course_name: str | None
    outing_date: date
    walked_minutes: int | None
    distance_meters: int | None
    rest_count: int | None
    finish_type: FinishType
    completed_to_end: bool
    location_visible_notice: str | None


class RecordPendingResponse(BaseModel):
    """기록 저장 중."""

    status: Literal["SAVING"] = "SAVING"
    retry_after_seconds: int
    message: str


class ReviewUpsertRequest(BaseModel):
    """후기 쓰기 · 고치기."""

    request_id: UUID
    message: str = Field(min_length=1, max_length=100)
    rating: int | None = Field(default=None, ge=1, le=5)


class ReviewUpsertResponse(BaseModel):
    """후기 결과."""

    review_id: str
    outing_id: str
    created: bool
    message: str


# API 명세 file_size_bytes 상한(줄인 뒤 1MB, NFR-P10). 서버 설정 photo.max_bytes는 더 좁힐 때만 씀
PHOTO_UPLOAD_MAX_BYTES = 1_048_576


class PhotoUploadKeyRequest(BaseModel):
    """사진 올리기 열쇠 요청."""

    photo_id: str = Field(min_length=1, max_length=64)
    file_size_bytes: int = Field(ge=1, le=PHOTO_UPLOAD_MAX_BYTES)
    content_type: Literal["image/jpeg", "image/webp"] = "image/jpeg"


class PhotoUploadKeyResponse(BaseModel):
    """사진 올리기 열쇠."""

    photo_key: str
    upload_url: str
    expires_at: datetime


class PhotoRegisterRequest(BaseModel):
    """사진 등록."""

    photo_id: str = Field(min_length=1, max_length=64)
    photo_key: str = Field(min_length=1, max_length=160)


class PhotoRegisterResponse(BaseModel):
    """사진 등록 결과."""

    photo_id: str
    outing_id: str
    registered_count: int
    message: str


class SurveyAnswerRequest(BaseModel):
    """나들이 뒤 질문 답."""

    skipped: StrictBool
    walked_together_to_end: StrictBool | None = None
    held_back: StrictBool | None = None
    held_back_reason: Literal["COULD_NOT_SAY", "DID_NOT_KNOW_WHERE"] | None = None
    satisfaction: int | None = Field(default=None, ge=1, le=5)


class SurveyAnswerResponse(BaseModel):
    """질문 답 결과."""

    first_answer_kept: bool
    message: str


class MemoryCard(BaseModel):
    """추억 카드."""

    outing_id: str
    course_id: str
    course_name: str | None
    outing_date: date
    cover_type: Literal["PHOTO", "REVIEW", "COURSE_PHOTO"]
    cover_photo_url: str | None = None
    cover_text: str | None = None


class MemorySummaryResponse(BaseModel):
    """메인 과거 이력."""

    total_points: int
    outings: list[MemoryCard]


class ReviewItem(BaseModel):
    """추억 상세 후기."""

    writer: Literal["ME", "PARTNER"]
    message: str
    rating: int | None = None


class PhotoItem(BaseModel):
    """추억 상세 사진."""

    photo_id: str
    view_url: str
    expires_at: datetime


class CheerItem(BaseModel):
    """응원 한 건(보낸 호칭 · 문구 · 점수)."""

    sender_title: str
    message: str
    points: int | None = None


class MemoryCheers(BaseModel):
    """추억 상세 응원."""

    visible_cheers: list[CheerItem]
    hidden_cheer_count: int


class MemoryDetailResponse(BaseModel):
    """추억 상세."""

    outing_id: str
    course_id: str
    course_name: str | None
    outing_date: date
    walked_minutes: int | None
    distance_meters: int | None
    rest_count: int | None
    finish_type: FinishType
    summary_line: str
    reviews: list[ReviewItem]
    photos: list[PhotoItem]
    photos_unavailable: bool
    cheers: MemoryCheers
    leave_memory_prompt: bool


class RoutePoint(BaseModel):
    """경로 점."""

    lat: float
    lng: float


class RestPlace(BaseModel):
    """쉰 곳."""

    rest_stop_id: str
    lat: float
    lng: float
    rested_minutes: int | None = None


class MemoryRouteResponse(BaseModel):
    """추억 지도."""

    outing_id: str
    available: bool
    route: list[RoutePoint] = Field(default_factory=list)
    rest_places: list[RestPlace] = Field(default_factory=list)
    message: str | None = None


class CourseLikeResponse(BaseModel):
    """이 길 좋았어요 결과."""

    outing_id: str
    course_id: str
    created: bool
    message: str
