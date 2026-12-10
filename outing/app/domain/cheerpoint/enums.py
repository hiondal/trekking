"""응원 · 포인트 열거 값."""

from enum import StrEnum


class CheerStatus(StrEnum):
    """응원 상태."""

    PENDING = "PENDING"
    OPENED = "OPENED"


class PointReason(StrEnum):
    """포인트 적립 사유(거리 · 걸음 수 · 시간 · 화장실 사유 없음)."""

    CHILD_CHEER = "CHILD_CHEER"
    WALK_REVIEW = "WALK_REVIEW"
    PHOTO = "PHOTO"
