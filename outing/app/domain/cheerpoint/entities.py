"""응원 · 포인트 엔티티(돈 · 선물 칸 없음)."""

from dataclasses import dataclass
from datetime import datetime

from app.domain.cheerpoint.enums import CheerStatus, PointReason


@dataclass(frozen=True)
class Cheer:
    """자녀 응원 한 건."""

    cheer_id: str
    request_id: str
    couple_id: str
    child_id: str
    sender_title: str
    recipient_parent_id: str
    preset_phrase_id: str | None
    message: str | None
    status: CheerStatus
    opened_outing_id: str | None = None
    opened_rest_id: str | None = None
    opened_at: datetime | None = None
    points: int | None = None


@dataclass(frozen=True)
class PointEntry:
    """포인트 통장 한 줄."""

    entry_id: str
    couple_id: str
    outing_id: str
    reason: PointReason
    unique_key: str
    points: int
    capped: bool
    earned_at: datetime


@dataclass(frozen=True)
class PointDecision:
    """적립 점수 판정."""

    points: int
    capped: bool
