"""출발 가능 여부 확인 서비스(S-2, 나들이 → 코스). 저장값만 읽음(바깥 호출 0회)."""

from __future__ import annotations

from app.application.models.api import DepartureCheckResponse, SourceCheckTime
from app.application.models.common import CourseError
from app.application.ports import ClockPort, ConfigPort, CourseRepositoryPort, UnitOfWorkPort, WeatherCachePort
from app.application.services.common import Messages
from app.application.services.policy import load_policy
from app.domain.control_rules import decide_control_status, departure_block_reason
from app.domain.shelter_rules import is_overdue
from app.domain.weather_rules import is_snapshot_valid


class DepartureCheckService:
    """함께 걷기 시작 때 1번 불리는 출발 확인을 맡음."""

    def __init__(
        self,
        courses: CourseRepositoryPort,
        weather_cache: WeatherCachePort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._courses, self._weather_cache, self._uow, self._clock, self._config = (
            courses,
            weather_cache,
            uow,
            clock,
            config,
        )

    def check(self, course_id: str, phone_bundle_version: int) -> DepartureCheckResponse:
        """출발 확인 결과를 돌려줌.

        방법: 통제 중 · 확인 불가 · 기준(3일) 밖이면 출발 막음. 휴대폰 묶음 판이 현재 판보다 낮으면 다시 받기 권함.
        특보는 막지 않고 싣기만 함(나들이가 한 번 더 물음).
        예외: 코스가 없으면 CourseError(COURSE_NOT_FOUND, 404).
        """
        policy = load_policy(self._config)
        now = self._clock.now()
        with self._uow.transaction():
            course = self._courses.get(course_id)
            if course is None:
                raise CourseError("COURSE_NOT_FOUND", Messages.COURSE_NOT_FOUND, 404)
            snapshot = self._weather_cache.get_snapshot(course.region_code)
        stale_hours = policy.safety.stale_after_hours
        block = departure_block_reason(course.control_sources, now, stale_hours)
        valid = snapshot is not None and is_snapshot_valid(snapshot, now, int(policy.value("weather_valid_hours")))
        today = policy.local_today(now)
        months = int(policy.value("shelter_recheck_months"))
        return DepartureCheckResponse(
            course_id=course.course_id,
            course_name=course.course_name,
            distinguishing_name=course.distinguishing_name,
            departure_allowed=block is None,
            block_reason=block,
            control_status=decide_control_status(course.control_sources, now, stale_hours),
            source_check_times=[
                SourceCheckTime(source_type=s.source_type, last_success_at=s.last_success_at)
                for s in course.control_sources
            ],
            current_bundle_version=course.bundle_version,
            redownload_recommended=phone_bundle_version < course.bundle_version,
            # 지난 저장값이라도 특보가 있었으면 그대로 실음(특보를 '없음'으로 바꾸지 않음).
            has_severe_warning=bool(snapshot and snapshot.has_severe_warning),
            warning_types=list(snapshot.warning_types) if snapshot else [],
            weather_status="VALID" if valid else "UNAVAILABLE",
            weather_base_time=snapshot.base_time if snapshot else None,
            has_overdue_shelter=any(is_overdue(s.last_checked_date, today, months) for s in course.shelters),
        )
