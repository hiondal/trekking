"""쉼터 현장 제보 접수 서비스(UFR-WALK-150). 제보만으로 쉼터 상태를 바꾸지 않음."""

from __future__ import annotations

import uuid

from app.application.models.api import ShelterReportResponse
from app.application.models.common import CourseError
from app.application.ports import (
    ClockPort,
    CourseRepositoryPort,
    ProcessedEventPort,
    ShelterReportRepositoryPort,
    UnitOfWorkPort,
)
from app.application.services.common import Messages
from app.domain.enums import ReportType

# 목적: 제보 번호를 처리한 사건 번호 표에 함께 적어 재전송 멱등을 보장함(같은 표, 사건 종류로 구분).
REPORT_EVENT_TYPE = "ShelterReportReceived"


class ShelterReportService:
    """[잠겼어요] · [없어졌어요] 제보를 묶음으로 셈(부부 번호 남기지 않음)."""

    def __init__(
        self,
        courses: CourseRepositoryPort,
        reports: ShelterReportRepositoryPort,
        processed: ProcessedEventPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
    ):
        self._courses, self._reports, self._processed, self._uow, self._clock = courses, reports, processed, uow, clock

    def report(self, course_id: str, shelter_id: str, report_type: ReportType, report_id: str) -> ShelterReportResponse:
        """제보를 접수함.

        방법: report_id가 처음이면 같은 쉼터 · 같은 종류의 처리 전 묶음에 +1(없으면 새 묶음),
        이미 받은 report_id면 다시 세지 않고 같은 응답.
        예외: 쉼터가 없거나 그 코스의 쉼터가 아니면 CourseError(SHELTER_NOT_FOUND, 404).
        """
        with self._uow.transaction():
            found = self._courses.find_shelter(shelter_id)
            if found is None or found.course_id != course_id:
                raise CourseError("SHELTER_NOT_FOUND", Messages.SHELTER_NOT_FOUND, 404)
            if self._processed.try_mark(report_id, REPORT_EVENT_TYPE):
                self._reports.add_or_increment(str(uuid.uuid4()), shelter_id, report_type, self._clock.now())
        return ShelterReportResponse(report_id=report_id, message=Messages.REPORT_THANKS)
