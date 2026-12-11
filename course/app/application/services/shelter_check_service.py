"""쉼터 확인 기한 관리 서비스(NFR-D02 · AFR-CRSE-020): 재확인 목록, 재확인 등록, 일일 점검."""

from __future__ import annotations

from app.application.models.api import (
    PendingShelterReport,
    ShelterRecheckItem,
    ShelterRecheckListResponse,
    ShelterRecheckRequest,
    ShelterRecheckResponse,
)
from app.application.models.common import CourseError, DependencyUnavailableError
from app.application.models.records import DailyCheckResult, OperationEntry, OperatorClaims
from app.application.ports import (
    ClockPort,
    ConfigPort,
    CourseRepositoryPort,
    OperationLogPort,
    OutboxPort,
    PhotoKeyPort,
    ShelterReportRepositoryPort,
    UnitOfWorkPort,
)
from app.application.services.common import Messages, new_event
from app.application.services.policy import load_policy
from app.domain.enums import CourseChangeReason, OutboxChannel, ShelterAvailability, ShelterCheckStatus
from app.domain.shelter_rules import is_overdue, overdue_days, recent_check_ratio


class ShelterCheckService:
    """쉼터 재확인 업무를 맡음. 사진 존재 확인은 PhotoKeyPort에 맡김."""

    def __init__(
        self,
        courses: CourseRepositoryPort,
        reports: ShelterReportRepositoryPort,
        photos: PhotoKeyPort,
        oplog: OperationLogPort,
        outbox: OutboxPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._courses, self._reports, self._photos, self._oplog = courses, reports, photos, oplog
        self._outbox, self._uow, self._clock, self._config = outbox, uow, clock, config

    def recheck_list(self) -> ShelterRecheckListResponse:
        """처리 전 제보 쉼터(맨 위)와 기한 지난 쉼터(기한 지난 날 순)를 돌려줌."""
        policy = load_policy(self._config)
        today = policy.local_today(self._clock.now())
        months = int(policy.value("shelter_recheck_months"))
        with self._uow.transaction():
            shelters = self._courses.list_shelters()
            pending = self._reports.list_pending()
            latest = self._reports.latest_daily_check()
        by_shelter: dict[str, list[PendingShelterReport]] = {}
        for group in pending:
            by_shelter.setdefault(group.shelter_id, []).append(
                PendingShelterReport(
                    report_group_id=group.report_group_id,
                    report_type=group.report_type,
                    report_count=group.report_count,
                    first_reported_at=group.first_reported_at,
                    last_reported_at=group.last_reported_at,
                )
            )
        items = []
        for s in shelters:
            reports = by_shelter.get(s.shelter_id, [])
            overdue = is_overdue(s.last_checked_date, today, months)
            if not reports and not overdue:
                continue
            status = ShelterCheckStatus.RECHECKING if overdue else s.check_status
            items.append(
                ShelterRecheckItem(
                    shelter_id=s.shelter_id,
                    course_id=s.course_id,
                    course_name=s.course_name,
                    shelter_name=s.shelter_name,
                    shelter_type=s.shelter_type,
                    last_checked_date=s.last_checked_date,
                    check_status=status,
                    overdue_days=overdue_days(s.last_checked_date, today, months),
                    pending_reports=reports,
                )
            )
        items.sort(key=lambda i: (not i.pending_reports, i.last_checked_date is not None, -i.overdue_days))
        ratio = recent_check_ratio(
            [s.last_checked_date for s in shelters], today, int(policy.value("recent_check_months"))
        )
        return ShelterRecheckListResponse(
            recent_check_ratio=round(ratio, 4),
            target_ratio=float(policy.value("recent_check_target_ratio")),
            checked_on=latest.checked_on if latest else None,
            items=items,
        )

    def _validate_recheck_input(self, shelter_id: str, request: ShelterRecheckRequest) -> None:
        """미래 확인 날짜 · 이 쉼터에 없는 제보 묶음 번호를 400으로 막음(쉼터가 영원히 '최근 확인'이 되는 것을 방지)."""
        errors: list[dict[str, str]] = []
        if request.checked_date > load_policy(self._config).local_today(self._clock.now()):
            errors.append({"field": "checked_date", "reason": "오늘보다 뒤 날짜는 쓸 수 없어요"})
        wanted = list(request.resolved_report_group_ids)
        if wanted:
            with self._uow.transaction():
                known = self._reports.existing_group_ids(shelter_id, wanted)
            errors.extend(
                {"field": "resolved_report_group_ids", "reason": group_id}
                for group_id in dict.fromkeys(wanted)
                if group_id not in known
            )
        if errors:
            raise CourseError("INVALID_REQUEST", Messages.INVALID_REQUEST, 400, errors)

    def recheck(
        self, operator: OperatorClaims, shelter_id: str, request: ShelterRecheckRequest
    ) -> ShelterRecheckResponse:
        """쉼터를 재확인됨으로 바꾸고 관련 제보를 처리 완료로 표시함.

        예외: 확인 날짜가 오늘(지역 날짜)보다 뒤이거나 이 쉼터에 없는 제보 묶음 번호면 INVALID_REQUEST(400),
        쉼터 없음 SHELTER_NOT_FOUND(404), 사진 키가 저장소에 없으면 PHOTO_REQUIRED(422),
        저장소 확인 실패 DEPENDENCY_UNAVAILABLE(503).
        부수효과: 쉼터 갱신 · 제보 처리 · CourseChanged(SHELTER_RECHECK) · 조작 기록을 한 트랜잭션으로.
        """
        with self._uow.transaction():
            found = self._courses.find_shelter(shelter_id)
        if found is None:
            raise CourseError("SHELTER_NOT_FOUND", Messages.SHELTER_NOT_FOUND, 404)
        self._validate_recheck_input(shelter_id, request)
        try:
            missing = [k for k in request.photo_keys if not self._photos.exists(k)]
        except DependencyUnavailableError as exc:
            raise CourseError("DEPENDENCY_UNAVAILABLE", Messages.DEPENDENCY_UNAVAILABLE, 503) from exc
        if missing:
            raise CourseError(
                "PHOTO_REQUIRED", Messages.PHOTO_REQUIRED, 422, [{"field": "photo_keys", "reason": k} for k in missing]
            )
        now = self._clock.now()
        availability = ShelterAvailability(request.availability)
        with self._uow.transaction():
            self._courses.update_shelter_check(
                shelter_id, request.checked_date, availability, list(request.photo_keys), operator.operator_id
            )
            resolved = self._reports.resolve(
                shelter_id, list(request.resolved_report_group_ids), operator.operator_id, now
            )
            self._outbox.append(
                new_event(
                    "CourseChanged",
                    {"course_id": found.course_id, "reason": CourseChangeReason.SHELTER_RECHECK.value},
                    OutboxChannel.INNER_EVENT,
                    now,
                )
            )
            self._oplog.append(
                OperationEntry(
                    operator.operator_id,
                    "SHELTER_RECHECKED",
                    shelter_id,
                    {
                        "availability": availability.value,
                        "resolved_report_count": resolved,
                        "checked_date": request.checked_date.isoformat(),
                    },
                    now,
                )
            )
        return ShelterRecheckResponse(
            shelter_id=shelter_id,
            check_status=ShelterCheckStatus.RECHECKED,
            last_checked_date=request.checked_date,
            availability=availability,
            resolved_report_count=resolved,
        )

    def run_daily_check(self, run_id: str) -> DailyCheckResult:
        """일일 확인 기한 점검(run_id 멱등). 기한 지난 쉼터를 RECHECKING으로 표시하고 지표를 남김.

        부수효과: 쉼터 상태 갱신, daily_shelter_check 저장, 측정 사건 ShelterCheckMeasured 적재(새 실행일 때만).
        """
        policy = load_policy(self._config)
        now = self._clock.now()
        today = policy.local_today(now)
        months = int(policy.value("shelter_recheck_months"))
        with self._uow.transaction():
            shelters = self._courses.list_shelters()
            overdue = [s.shelter_id for s in shelters if is_overdue(s.last_checked_date, today, months)]
            ratio = recent_check_ratio(
                [s.last_checked_date for s in shelters], today, int(policy.value("recent_check_months"))
            )
            result = DailyCheckResult(run_id, today, round(ratio, 4), overdue)
            if self._reports.save_daily_check(result):
                self._courses.set_shelter_check_status(overdue, ShelterCheckStatus.RECHECKING)
                self._outbox.append(
                    new_event(
                        "ShelterCheckMeasured",
                        {
                            "checked_on": today.isoformat(),
                            "recent_check_ratio": result.recent_check_ratio,
                            "overdue_count": len(overdue),
                            "shelter_count": len(shelters),
                        },
                        OutboxChannel.SERVICE_EVENT,
                        now,
                    )
                )
        return result
