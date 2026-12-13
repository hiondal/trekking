"""통제 정보 서비스(AFR-CRSE-030 · NFR-D04): 운영자 수기 확인, 운영자 통제 현황, 정기 갱신."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import datetime

from app.application.models.api import (
    ControlCheckRequest,
    ControlCheckResponse,
    ControlStatusOverviewResponse,
    CourseControlStatusItem,
    SourceFetchStatus,
)
from app.application.models.common import CourseError, DependencyUnavailableError
from app.application.models.records import OperationEntry, OperatorClaims, PublicTrailRecord
from app.application.ports import (
    ClockPort,
    ConfigPort,
    ControlFeedPort,
    CourseRepositoryPort,
    OperationLogPort,
    OutboxPort,
    SourceFetchRepositoryPort,
    TrailCatalogPort,
    UnitOfWorkPort,
)
from app.application.services.common import Messages, new_event, source_statuses
from app.application.services.policy import CoursePolicy, load_policy
from app.domain.control_rules import decide_control_status, is_source_stale
from app.domain.entities import ControlSource, Course
from app.domain.enums import CheckMethod, ControlSourceType, CourseChangeReason, OutboxChannel

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ControlRefreshSummary:
    """정기 갱신 결과."""

    fetched_sources: list[str]
    failed_sources: list[str]
    changed_courses: list[str]
    public_trails: int


class ControlService:
    """코스 통제 상태를 출처별 마지막 성공값으로 판정 · 저장함.

    자동 출처 조회는 ControlFeedPort, 공공 코스 정보는 TrailCatalogPort에 맡김. 상태가 바뀐 코스만 CourseChanged.
    """

    def __init__(
        self,
        courses: CourseRepositoryPort,
        fetches: SourceFetchRepositoryPort,
        feeds: list[ControlFeedPort],
        catalogs: list[TrailCatalogPort],
        oplog: OperationLogPort,
        outbox: OutboxPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._courses, self._fetches, self._feeds, self._catalogs = courses, fetches, feeds, catalogs
        self._oplog, self._outbox, self._uow, self._clock, self._config = oplog, outbox, uow, clock, config

    def _apply_status(self, course: Course, now: datetime, policy: CoursePolicy) -> bool:
        """코스 통제 상태를 다시 판정해 저장함. 바뀌었으면 CourseChanged(CONTROL_STATUS) 적재 후 True."""
        status = decide_control_status(course.control_sources, now, policy.safety.stale_after_hours)
        changed = status != course.control_status
        self._courses.update_control_status(course.course_id, status, now, now if changed else None)
        if changed:
            self._outbox.append(
                new_event(
                    "CourseChanged",
                    {"course_id": course.course_id, "reason": CourseChangeReason.CONTROL_STATUS.value},
                    OutboxChannel.INNER_EVENT,
                    now,
                )
            )
        return changed

    def register_manual_check(
        self, operator: OperatorClaims, course_id: str, request: ControlCheckRequest
    ) -> ControlCheckResponse:
        """운영자가 공식 공지로 확인한 통제 여부를 등록하고 코스 상태를 다시 판정함.

        예외: 코스 없음 COURSE_NOT_FOUND(404), 코스 출처 목록 밖 출처 SOURCE_NOT_IN_COURSE(400).
        부수효과: 수기 확인 기록 · 출처 값 · 상태 저장, 바뀌었으면 CourseChanged, 조작 기록을 한 트랜잭션으로.
        """
        policy = load_policy(self._config)
        now = self._clock.now()
        with self._uow.transaction():
            course = self._courses.get(course_id)
            if course is None:
                raise CourseError("COURSE_NOT_FOUND", Messages.COURSE_NOT_FOUND, 404)
            target = next((s for s in course.control_sources if s.source_type == request.source_type), None)
            if target is None:
                raise CourseError(
                    "SOURCE_NOT_IN_COURSE",
                    Messages.SOURCE_NOT_IN_COURSE,
                    400,
                    [{"field": "source_type", "reason": "SOURCE_NOT_IN_COURSE"}],
                )
            self._courses.add_manual_check(
                course_id,
                request.source_type,
                request.is_controlled,
                request.checked_at,
                request.official_notice_url,
                operator.operator_id,
            )
            updated = replace(target, is_controlled=request.is_controlled, last_success_at=request.checked_at)
            self._courses.update_control_source(course_id, updated)
            course.control_sources = [updated if s is target else s for s in course.control_sources]
            changed = self._apply_status(course, now, policy)
            self._oplog.append(
                OperationEntry(
                    operator.operator_id,
                    "CONTROL_MANUAL_CHECK",
                    course_id,
                    {
                        "source_type": request.source_type.value,
                        "is_controlled": request.is_controlled,
                        "official_notice_url": request.official_notice_url,
                        "status_changed": changed,
                    },
                    now,
                )
            )
            fresh = self._courses.get(course_id)
        assert fresh is not None  # 같은 트랜잭션에서 방금 읽은 코스
        return ControlCheckResponse(
            course_id=course_id,
            control_status=fresh.control_status,
            status_changed=changed,
            status_changed_at=fresh.control_status_changed_at,
        )

    def overview(self) -> ControlStatusOverviewResponse:
        """운영자 화면 63: 출처별 마지막 성공 · 오래됨, 코스별 상태(바뀐 길이 맨 위)."""
        policy = load_policy(self._config)
        now = self._clock.now()
        stale_hours = policy.safety.stale_after_hours
        agencies: dict[str, str] = policy.value("control_source_agencies")
        with self._uow.transaction():
            courses = self._courses.list_all()
            states = {s.source_type: s for s in self._fetches.list_states()}
        sources = []
        for source_type in ControlSourceType:
            in_use = [s for c in courses for s in c.control_sources if s.source_type == source_type]
            method = CheckMethod.AUTO if any(s.check_method == CheckMethod.AUTO for s in in_use) else CheckMethod.MANUAL
            state = states.get(source_type)
            last: datetime | None
            if method == CheckMethod.AUTO and state is not None:
                last = state.fetched_at
            else:
                successes = [s.last_success_at for s in in_use if s.last_success_at is not None]
                last = min(successes) if successes and len(successes) == len(in_use) else None
            probe = ControlSource(source_type, agencies[source_type.value], None, None, method, False, last)
            sources.append(
                SourceFetchStatus(
                    source_type=source_type,
                    agency_name=agencies[source_type.value],
                    check_method=method,
                    last_success_at=last,
                    is_stale=bool(in_use) and is_source_stale(probe, now, stale_hours),
                )
            )
        ordered = sorted(
            courses,
            key=lambda c: (
                c.control_status_changed_at is None,
                -(c.control_status_changed_at.timestamp() if c.control_status_changed_at else 0),
                c.course_name,
            ),
        )
        items = [
            CourseControlStatusItem(
                course_id=c.course_id,
                course_name=c.course_name,
                control_status=decide_control_status(c.control_sources, now, stale_hours),
                status_checked_at=c.control_status_checked_at,
                status_changed_at=c.control_status_changed_at,
                sources=source_statuses(c),
            )
            for c in ordered
        ]
        return ControlStatusOverviewResponse(
            sources=sources, courses=items, stale_after_hours=stale_hours, checked_at=now
        )

    def _refresh_public_trails(self, policy: CoursePolicy) -> int:
        """설정 public_trail_queries(지역 → 검색어)로 공공 코스 정보를 갱신함. 실패한 검색은 건너뜀."""
        timeout = float(policy.value("control_job_timeout_seconds"))
        records: list[PublicTrailRecord] = []
        for region_code, queries in policy.value("public_trail_queries").items():
            for catalog in self._catalogs:
                for query in queries:
                    try:
                        records.extend(catalog.fetch(region_code, query, timeout))
                    except DependencyUnavailableError as exc:
                        logger.warning("공공 코스 정보 실패(%s, %s): %s", region_code, query, exc)
        if not records:
            return 0
        with self._uow.transaction():
            return self._fetches.upsert_public_trails(records)

    def refresh_all(self) -> ControlRefreshSummary:
        """통제 정보 정기 갱신(두 출처 독립 조회, 출처별 마지막 성공값 유지).

        방법: 켜진 자동 출처마다 재시도(설정 control_job_retry_count) 조회 → 성공한 출처만 코스 출처 값 갱신 →
        모든 코스 상태 다시 판정(3일 넘은 출처는 확인 불가) → 바뀐 코스만 CourseChanged(CONTROL_STATUS).
        부수효과: source_fetch_result · control_source · course 갱신, 공공 코스 정보 갱신.
        """
        policy = load_policy(self._config)
        attempts = 1 + int(policy.value("control_job_retry_count"))
        timeout = float(policy.value("control_job_timeout_seconds"))
        with self._uow.transaction():
            courses = self._courses.list_all()
        fetched, failed = [], []
        for feed in self._feeds:
            if not feed.is_enabled():
                continue
            stype = feed.source_type()
            targets = [
                (c, s)
                for c in courses
                for s in c.control_sources
                if s.source_type == stype and s.check_method == CheckMethod.AUTO
            ]
            refs = sorted({s.source_ref for _, s in targets if s.source_ref})
            result = None
            for attempt in range(attempts):
                try:
                    result = feed.fetch(refs, timeout)
                    break
                except DependencyUnavailableError as exc:
                    logger.warning("통제 출처 실패(%s, 시도 %d): %s", stype.value, attempt + 1, exc)
            if result is None:
                failed.append(stype.value)
                continue
            fetched.append(stype.value)
            controlled = set(result.controlled_refs)
            with self._uow.transaction():
                self._fetches.save(result)
                for course, source in targets:
                    updated = replace(
                        source, is_controlled=source.source_ref in controlled, last_success_at=result.fetched_at
                    )
                    self._courses.update_control_source(course.course_id, updated)
        now = self._clock.now()
        changed: list[str] = []
        with self._uow.transaction():
            for course in self._courses.list_all():
                if self._apply_status(course, now, policy):
                    changed.append(course.course_id)
        trails = self._refresh_public_trails(policy)
        return ControlRefreshSummary(fetched, failed, changed, trails)
