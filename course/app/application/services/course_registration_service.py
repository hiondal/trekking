"""코스 등록 서비스(AFR-CRSE-010). 등록 검사 → 코스 모델 저장 → CourseChanged 적재 · 조작 기록."""

from __future__ import annotations

import uuid
from typing import Any

from app.application.models.api import CourseRegistrationRequest, CourseRegistrationResponse
from app.application.models.common import CourseError, DependencyUnavailableError, GpxInvalidError
from app.application.models.records import OperationEntry, OperatorClaims, ParsedGpx
from app.application.ports import (
    ClockPort,
    ConfigPort,
    CourseRepositoryPort,
    GpxParserPort,
    OperationLogPort,
    OutboxPort,
    PhotoKeyPort,
    SourceFetchRepositoryPort,
    UnitOfWorkPort,
    WeatherCachePort,
)
from app.application.services.common import Messages, new_event
from app.application.services.policy import CoursePolicy, load_policy
from app.domain.entities import (
    AccessPath,
    Checkpoint,
    ControlSource,
    Course,
    CourseSegment,
    GeoPoint,
    Shelter,
)
from app.domain.enums import (
    CheckMethod,
    ControlStatus,
    CourseChangeReason,
    OutboxChannel,
    ShelterCheckStatus,
    SlopeLevel,
    VerificationStatus,
)
from app.domain.registration_rules import (
    Deficiency,
    RegistrationDraft,
    SegmentDraft,
    ShelterDraft,
    validate_registration,
)


def ascent_level_from(parsed: ParsedGpx, thresholds: dict[str, float]) -> SlopeLevel:
    """경로 파일 고도로 오르막 정도를 정함. 고도가 없으면 UNCONFIRMED.

    인자: thresholds는 설정 ascent_thresholds_m_per_km(LOW · MEDIUM 상한, km당 오르막 m).
    """
    if parsed.uphill_m is None or parsed.distance_km <= 0:
        return SlopeLevel.UNCONFIRMED
    per_km = parsed.uphill_m / parsed.distance_km
    if per_km <= thresholds["LOW"]:
        return SlopeLevel.LOW
    if per_km <= thresholds["MEDIUM"]:
        return SlopeLevel.MEDIUM
    return SlopeLevel.HIGH


class CourseRegistrationService:
    """운영자가 보낸 경로 파일 · 코스 정보를 검사하고 코스 모델로 저장함."""

    def __init__(
        self,
        courses: CourseRepositoryPort,
        fetches: SourceFetchRepositoryPort,
        gpx: GpxParserPort,
        photos: PhotoKeyPort,
        oplog: OperationLogPort,
        outbox: OutboxPort,
        regions: WeatherCachePort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._courses, self._fetches, self._gpx, self._photos = courses, fetches, gpx, photos
        self._regions = regions
        self._oplog, self._outbox, self._uow, self._clock, self._config = oplog, outbox, uow, clock, config

    def max_gpx_bytes(self) -> int:
        """경로 파일 최대 크기(설정 gpx_max_bytes). 표현 계층이 413 판단 전에 읽음."""
        return int(load_policy(self._config).value("gpx_max_bytes"))

    @staticmethod
    def _check_refs(request: CourseRegistrationRequest, endpoints: list[str]) -> None:
        """구간이 가리키는 지점이 시작 · 끝 · 쉼터 참조 이름 안인지, 순서가 겹치지 않는지 확인함."""
        refs = {s.client_ref for s in request.shelters} | set(endpoints)
        errors = []
        if len({s.client_ref for s in request.shelters}) != len(request.shelters):
            errors.append({"field": "shelters.client_ref", "reason": "DUPLICATED"})
        if len({s.order for s in request.segments}) != len(request.segments):
            errors.append({"field": "segments.order", "reason": "DUPLICATED"})
        for seg in request.segments:
            for name, ref in (("from_point_ref", seg.from_point_ref), ("to_point_ref", seg.to_point_ref)):
                if ref not in refs:
                    errors.append({"field": f"segments[{seg.order}].{name}", "reason": "UNKNOWN_REF"})
        if errors:
            raise CourseError("INVALID_REQUEST", Messages.INVALID_REQUEST, 400, errors)

    def _missing_photos(self, request: CourseRegistrationRequest) -> list[str]:
        keys = list(request.photo_keys) + [k for s in request.shelters for k in s.photo_keys]
        try:
            return [k for k in dict.fromkeys(keys) if not self._photos.exists(k)]
        except DependencyUnavailableError as exc:
            raise CourseError("DEPENDENCY_UNAVAILABLE", Messages.DEPENDENCY_UNAVAILABLE, 503) from exc

    @staticmethod
    def _draft(
        request: CourseRegistrationRequest, gpx_error: str | None, missing: list[str], same: bool
    ) -> RegistrationDraft:
        return RegistrationDraft(
            course_name=request.course_name,
            distinguishing_name=request.distinguishing_name,
            checked_by=request.checked_by,
            checked_date=request.checked_date,
            segments=[
                SegmentDraft(s.order, s.standard_minutes, s.measured_by, s.measured_date) for s in request.segments
            ],
            shelters=[
                ShelterDraft(
                    index=i,
                    client_ref=s.client_ref,
                    is_off_course=s.is_off_course,
                    has_access_path=s.access_path is not None,
                    access_measured_by=s.access_path.measured_by if s.access_path else None,
                    access_measured_date=s.access_path.measured_date if s.access_path else None,
                    checked_by=s.checked_by,
                    checked_date=s.checked_date,
                )
                for i, s in enumerate(request.shelters)
            ],
            control_source_count=len(request.control_sources),
            gpx_valid=gpx_error is None,
            gpx_error=gpx_error,
            missing_photo_keys=missing,
            same_name_exists=same,
        )

    def _build_course(
        self, request: CourseRegistrationRequest, parsed: ParsedGpx, policy: CoursePolicy, course_id: str
    ) -> Course:
        agencies: dict[str, str] = policy.value("control_source_agencies")
        auto_types = set(policy.value("auto_control_sources"))
        sources = [
            ControlSource(
                source_type=c.source_type,
                agency_name=agencies[c.source_type.value],
                source_ref=c.source_ref,
                official_site_url=c.official_site_url,
                # 출처 쪽 코드가 있어야 자동 수집 결과와 대조할 수 있음. 코드가 없으면 수기 확인으로 둠.
                check_method=CheckMethod.AUTO
                if c.source_type.value in auto_types and c.source_ref
                else CheckMethod.MANUAL,
                is_controlled=None,
                last_success_at=None,
            )
            for c in request.control_sources
        ]
        shelters = [
            Shelter(
                shelter_id=str(uuid.uuid4()),
                course_id=course_id,
                client_ref=s.client_ref,
                shelter_type=s.shelter_type,
                name=s.name,
                order=i + 1,
                location=GeoPoint(s.location.lat, s.location.lng),
                is_off_course=s.is_off_course,
                access_path=AccessPath(
                    walk_minutes=s.access_path.walk_minutes,
                    distance_m=s.access_path.distance_m,
                    description=s.access_path.description,
                    measured_by=str(s.access_path.measured_by),
                    measured_date=s.access_path.measured_date,  # type: ignore[arg-type]
                )
                if s.access_path
                else None,
                availability=s.availability,
                check_status=ShelterCheckStatus.CONFIRMED,
                last_checked_date=s.checked_date,
                photo_keys=list(s.photo_keys),
                checked_by=s.checked_by,
            )
            for i, s in enumerate(request.shelters)
        ]
        segments = [
            CourseSegment(
                order=s.order,
                from_point_ref=s.from_point_ref,
                to_point_ref=s.to_point_ref,
                standard_minutes=s.standard_minutes,
                measured_by=s.measured_by,
                measured_date=s.measured_date,
                checkpoints=[
                    Checkpoint(c.name, c.cumulative_standard_minutes, GeoPoint(c.location.lat, c.location.lng))
                    for c in s.checkpoints
                ],
            )
            for s in sorted(request.segments, key=lambda x: x.order)
        ]
        return Course(
            course_id=course_id,
            course_name=request.course_name,
            distinguishing_name=request.distinguishing_name,
            region_code=request.region_code,
            route_points=parsed.points,
            start=parsed.points[0],
            distance_km=round(parsed.distance_km, 2),
            distance_verification=VerificationStatus.CONFIRMED,
            ascent_level=ascent_level_from(parsed, policy.value("ascent_thresholds_m_per_km")),
            stair_level=SlopeLevel.UNCONFIRMED,
            photo_keys=list(request.photo_keys),
            control_status=ControlStatus.UNVERIFIABLE,
            control_status_checked_at=None,
            control_status_changed_at=None,
            like_count=0,
            bundle_version=0,
            checked_by=str(request.checked_by),
            checked_date=request.checked_date,  # type: ignore[arg-type]
            measured_season=request.measured_season,
            segments=segments,
            shelters=shelters,
            licenses=self._fetches.list_region_licenses(request.region_code),
            control_sources=sources,
        )

    def _log(self, operator: OperatorClaims, action: str, target: str, detail: dict[str, Any]) -> None:
        self._oplog.append(OperationEntry(operator.operator_id, action, target, detail, self._clock.now()))

    def register(
        self, operator: OperatorClaims, request: CourseRegistrationRequest, gpx_data: bytes
    ) -> CourseRegistrationResponse:
        """코스를 등록함.

        방법: 경로 파일 크기 → 참조 이름 → 경로 해석 · 사진 존재 · 같은 이름 확인 → 등록 검사 순.
        예외: 크기 초과 FILE_TOO_LARGE(413), 참조 오류 INVALID_REQUEST(400), 지역 없음 INVALID_REQUEST(400),
        검사 탈락 COURSE_VALIDATION_FAILED(422, deficiencies 포함).
        부수효과: 탈락 · 통과 모두 조작 기록. 통과 시 코스 저장 + CourseChanged(REGISTERED) 적재를 한 트랜잭션으로.
        """
        policy = load_policy(self._config)
        if len(gpx_data) > int(policy.value("gpx_max_bytes")):
            raise CourseError("FILE_TOO_LARGE", Messages.FILE_TOO_LARGE, 413)
        self._check_refs(request, list(policy.value("segment_endpoint_refs")))
        parsed: ParsedGpx | None = None
        gpx_error: str | None = None
        try:
            parsed = self._gpx.parse(gpx_data)
        except GpxInvalidError as exc:
            gpx_error = str(exc)
        missing = self._missing_photos(request)
        with self._uow.transaction():
            if self._regions.get_grid(request.region_code) is None:
                raise CourseError(
                    "INVALID_REQUEST",
                    Messages.INVALID_REQUEST,
                    400,
                    [{"field": "region_code", "reason": "UNKNOWN_REGION"}],
                )
            same = self._courses.name_exists(request.course_name)
        deficiencies: list[Deficiency] = validate_registration(
            self._draft(request, gpx_error, missing, same), int(policy.value("max_segment_minutes"))
        )
        if deficiencies or parsed is None:
            items = [
                {"segment_order": d.segment_order, "field": d.field, "reason": d.reason.value, "detail": d.detail}
                for d in deficiencies
            ]
            with self._uow.transaction():
                self._log(operator, "COURSE_REGISTER_REJECTED", request.course_name[:64], {"deficiencies": items})
            raise CourseError(
                "COURSE_VALIDATION_FAILED", Messages.VALIDATION_FAILED, 422, extra={"deficiencies": items}
            )
        course_id = str(uuid.uuid4())
        now = self._clock.now()
        with self._uow.transaction():
            course = self._build_course(request, parsed, policy, course_id)
            self._courses.add(course)
            self._outbox.append(
                new_event(
                    "CourseChanged",
                    {"course_id": course_id, "reason": CourseChangeReason.REGISTERED.value},
                    OutboxChannel.INNER_EVENT,
                    now,
                )
            )
            self._log(operator, "COURSE_REGISTERED", course_id, {"course_name": request.course_name})
        return CourseRegistrationResponse(course_id=course_id)
