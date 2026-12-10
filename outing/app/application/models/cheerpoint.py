"""응원 · 포인트 요청 · 응답 모델(돈 · 선물 칸 없음)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.application.models.record import CheerItem


class CheerSendRequest(BaseModel):
    """자녀 응원 미리 보내기."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    recipient_parent_id: str = Field(min_length=1, max_length=64)
    preset_phrase_id: str | None = Field(default=None, max_length=64)
    message: str | None = Field(default=None, max_length=60)
    sender_title: str = Field(min_length=1, max_length=10)


class CheerSendResponse(BaseModel):
    """응원 저장 결과."""

    cheer_id: str
    status: Literal["PENDING"] = "PENDING"
    message: str


class RestCheerResponse(BaseModel):
    """쉼에서 열린 응원."""

    rest_id: str
    cheer: CheerItem | None = None
    message: str | None = None


class PointHistoryItem(BaseModel):
    """포인트 이력 한 줄."""

    earned_at: datetime
    reason: Literal["CHILD_CHEER", "WALK_REVIEW", "PHOTO"]
    points: int


class PointHistoryResponse(BaseModel):
    """포인트 이력."""

    page: int
    size: int
    has_next: bool
    items: list[PointHistoryItem]
