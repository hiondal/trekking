"""기록 묶음 열거 값."""

from enum import StrEnum


class CoverType(StrEnum):
    """추억 카드 대표 그림 종류."""

    PHOTO = "PHOTO"
    REVIEW = "REVIEW"
    COURSE_PHOTO = "COURSE_PHOTO"


class HeldBackReason(StrEnum):
    """참은 까닭."""

    COULD_NOT_SAY = "COULD_NOT_SAY"
    DID_NOT_KNOW_WHERE = "DID_NOT_KNOW_WHERE"
