"""추억 카드 · 한 줄 요약 규칙(규칙 틀 문장만, AI 문장 없음)."""

from app.domain.record.entities import MemorySource, OutingRecord
from app.domain.record.enums import CoverType


def cover_type(source: MemorySource) -> CoverType:
    """대표 그림은 사진 → 후기 → 코스 사진 순으로 고름."""
    if source.first_photo_key:
        return CoverType.PHOTO
    if source.first_review_message:
        return CoverType.REVIEW
    return CoverType.COURSE_PHOTO


def summary_line(record: OutingRecord) -> str:
    """기록 값으로 만든 한 줄 요약(없는 값은 문장에서 뺌)."""
    parts: list[str] = [record.course_name or "함께 걸은 길"]
    if record.values.walked_minutes is not None:
        parts.append(f"{record.values.walked_minutes}분")
    if record.values.rest_count is not None:
        parts.append(f"쉼 {record.values.rest_count}번")
    tail = "끝까지 함께 걸었어요" if record.completed_to_end else "함께 걸었어요"
    return " · ".join(parts) + f", {tail}"


def leave_memory_prompt(review_count: int, photo_count: int) -> bool:
    """후기 · 사진이 하나도 없으면 남기기 안내."""
    return review_count == 0 and photo_count == 0
