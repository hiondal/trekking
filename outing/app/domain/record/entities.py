"""기록 묶음 엔티티."""

from dataclasses import dataclass, field
from datetime import date, datetime

from app.domain.entities import MeasuredRecord
from app.domain.walk.enums import FinishType


@dataclass(frozen=True)
class OutingRecord:
    """나들이 기록(좌표 없음)."""

    outing_id: str
    couple_id: str
    pseudonym_id: str
    person_ids: tuple[str, ...]
    course_id: str
    course_name: str | None
    outing_date: date
    started_at: datetime
    ended_at: datetime
    values: MeasuredRecord
    finish_type: FinishType
    completed_to_end: bool
    location_visible_person_ids: tuple[str, ...] = ()

    def partner_of(self, person_id: str) -> str | None:
        """기록 참여자 중 배우자 번호."""
        for item in self.person_ids:
            if item != person_id:
                return item
        return None


@dataclass(frozen=True)
class Review:
    """후기 한 줄."""

    review_id: str
    outing_id: str
    writer_id: str
    recipient_id: str
    message: str
    rating: int | None
    request_id: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Photo:
    """사진 키."""

    outing_id: str
    photo_id: str
    uploader_id: str
    photo_key: str
    size_bytes: int
    registered_at: datetime


@dataclass(frozen=True)
class SurveyAnswer:
    """나들이 뒤 질문 답(배우자 · 자녀 화면 노출 없음)."""

    outing_id: str
    person_id: str
    skipped: bool
    answered_at: datetime
    walked_together_to_end: bool | None = None
    held_back: bool | None = None
    held_back_reason: str | None = None
    satisfaction: int | None = None


@dataclass(frozen=True)
class MemorySource:
    """추억 카드 한 장을 만들 재료."""

    record: OutingRecord
    first_photo_key: str | None = None
    first_review_message: str | None = None
    photo_count: int = 0
    review_count: int = 0
    extra: dict[str, str] = field(default_factory=dict)
