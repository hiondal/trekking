"""코스 등록 검사 규칙(AFR-CRSE-010). 모자란 값을 구간 단위로 모두 모아 돌려줌."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.domain.enums import DeficiencyReason


@dataclass(frozen=True)
class Deficiency:
    """등록 검사 탈락 한 건(어느 구간 · 어느 칸 · 무엇이 모자란지)."""

    segment_order: int | None
    field: str
    reason: DeficiencyReason
    detail: str


@dataclass(frozen=True)
class SegmentDraft:
    """검사 대상 구간 값."""

    order: int
    standard_minutes: int | None
    measured_by: str | None
    measured_date: date | None


@dataclass(frozen=True)
class ShelterDraft:
    """검사 대상 쉼터 값."""

    index: int
    client_ref: str
    is_off_course: bool
    has_access_path: bool
    access_measured_by: str | None
    access_measured_date: date | None
    checked_by: str | None
    checked_date: date | None


@dataclass(frozen=True)
class RegistrationDraft:
    """코스 등록 검사 입력 묶음."""

    course_name: str
    distinguishing_name: str | None
    checked_by: str | None
    checked_date: date | None
    segments: list[SegmentDraft]
    shelters: list[ShelterDraft]
    control_source_count: int
    gpx_valid: bool
    gpx_error: str | None
    missing_photo_keys: list[str] = field(default_factory=list)
    same_name_exists: bool = False


def _blank(value: str | None) -> bool:
    return value is None or not value.strip()


def validate_registration(draft: RegistrationDraft, max_segment_minutes: int) -> list[Deficiency]:
    """등록 검사 결과(모자란 목록)를 돌려줌. 빈 목록이면 통과.

    인자: max_segment_minutes는 설정값(40). 40분까지 통과, 41분부터 막음.
    """
    found: list[Deficiency] = []
    if not draft.gpx_valid:
        found.append(
            Deficiency(None, "gpx_file", DeficiencyReason.GPX_INVALID, draft.gpx_error or "경로 파일을 읽지 못함")
        )
    if _blank(draft.checked_by) or draft.checked_date is None:
        found.append(
            Deficiency(None, "checked_by", DeficiencyReason.CHECKER_OR_DATE_MISSING, "코스 확인한 사람 · 날짜")
        )
    if draft.same_name_exists and _blank(draft.distinguishing_name):
        found.append(
            Deficiency(
                None,
                "distinguishing_name",
                DeficiencyReason.DUPLICATE_NAME_NEEDS_DISTINCTION,
                f"'{draft.course_name}' 이름의 코스가 이미 있음",
            )
        )
    if draft.control_source_count == 0:
        found.append(Deficiency(None, "control_sources", DeficiencyReason.CONTROL_SOURCES_EMPTY, "통제 정보 출처 없음"))
    for seg in draft.segments:
        name = f"segments[{seg.order}]"
        if seg.standard_minutes is None:
            found.append(
                Deficiency(
                    seg.order, f"{name}.standard_minutes", DeficiencyReason.STANDARD_TIME_MISSING, "표준시간 없음"
                )
            )
        elif seg.standard_minutes > max_segment_minutes:
            found.append(
                Deficiency(
                    seg.order,
                    f"{name}.standard_minutes",
                    DeficiencyReason.REST_INTERVAL_OVER_40,
                    f"{seg.standard_minutes}분(최대 {max_segment_minutes}분)",
                )
            )
        if _blank(seg.measured_by) or seg.measured_date is None:
            found.append(
                Deficiency(seg.order, f"{name}.measured_by", DeficiencyReason.CHECKER_OR_DATE_MISSING, "잰 사람 · 날짜")
            )
    for sh in draft.shelters:
        name = f"shelters[{sh.index}]"
        if sh.is_off_course and not sh.has_access_path:
            found.append(
                Deficiency(
                    None, f"{name}.access_path", DeficiencyReason.ACCESS_PATH_MISSING, f"{sh.client_ref} 접근로 없음"
                )
            )
        if sh.has_access_path and (_blank(sh.access_measured_by) or sh.access_measured_date is None):
            found.append(
                Deficiency(
                    None,
                    f"{name}.access_path",
                    DeficiencyReason.CHECKER_OR_DATE_MISSING,
                    f"{sh.client_ref} 접근로 잰 사람",
                )
            )
        if _blank(sh.checked_by) or sh.checked_date is None:
            found.append(
                Deficiency(
                    None, f"{name}.checked_by", DeficiencyReason.CHECKER_OR_DATE_MISSING, f"{sh.client_ref} 확인한 사람"
                )
            )
    for key in draft.missing_photo_keys:
        found.append(Deficiency(None, "photo_keys", DeficiencyReason.PHOTO_NOT_UPLOADED, key))
    return found
