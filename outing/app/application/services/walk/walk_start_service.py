"""함께 걷기 시작 · 참여 · 준비 · 상태 조회 유스케이스(UFR-WALK-010)."""

from dataclasses import dataclass
from datetime import datetime

from app.application.models.common import (
    DependencyUnavailableError,
    OutingError,
    ParentClaims,
    forbidden,
    not_found,
    unavailable,
)
from app.application.models.events import DepartureStatus
from app.application.models.walk import (
    OutingParticipantView,
    OutingReadyRequest,
    OutingReadyResponse,
    OutingStartRequest,
    OutingStartResponse,
    OutingStatusResponse,
    PendingInvitation,
    PendingInvitationListResponse,
)
from app.application.ports import (
    ClockPort,
    ConfigPort,
    CourseClientPort,
    LocationAuditPort,
    LocationStorePort,
    MemberClientPort,
    OutboxPort,
    OutingRepositoryPort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import push_to
from app.domain.walk.entities import LocationAuditEntry, Outing, Participant
from app.domain.walk.enums import AuditKind, DepartureCheck, NotificationType, OutingStatus, ParticipantStatus
from app.domain.walk.outing_rules import all_ready, status_after_join


@dataclass
class WalkStartService:
    """함께 걷기 시작 · 참여 · 준비."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    outbox: OutboxPort
    audit: LocationAuditPort
    config: ConfigPort
    course_client: CourseClientPort
    member_client: MemberClientPort
    location_store: LocationStorePort
    clock: ClockPort

    def start(self, claims: ParentClaims, request: OutingStartRequest) -> tuple[int, OutingStartResponse]:
        """시작 요청 처리. 진행 중 나들이가 있으면 참여, 없으면 S-2 · S-3 확인 뒤 새 나들이."""
        course_id = str(request.course_id)
        existing = self.outings.find_by_start_request(str(request.start_request_id))
        if existing is None:
            existing = self.outings.find_open_by_couple(claims.couple_id)
        if existing is not None and existing.couple_id == claims.couple_id:
            return self._join(claims, existing, str(request.start_request_id))

        departure = self._check_departure(course_id, request.bundle_version)
        if departure is not None and not departure.allowed:
            raise OutingError("COURSE_NOT_STARTABLE", "지금은 이 길을 걸을 수 없어요", 409)
        check = DepartureCheck.CONFIRMED if departure is not None else DepartureCheck.UNVERIFIED
        warning = bool(departure and departure.weather_warning)
        if warning and not request.weather_warning_acknowledged:
            return 200, OutingStartResponse(
                result="WEATHER_WARNING_CONFIRM_REQUIRED",
                outing_id=None,
                status=None,
                course_id=course_id,
                weather_warning=True,
                departure_check=check,
                message="오늘은 쉬어 가요",
            )
        try:
            profile = self.member_client.get_notification_profile(claims.couple_id)
        except DependencyUnavailableError as exc:
            raise unavailable() from exc
        if claims.person_id not in profile.device_tokens:
            raise forbidden("부부 정보를 확인할 수 없어요")
        if request.pacesetter_person_id not in profile.device_tokens:
            raise OutingError("INVALID_REQUEST", "판정 기준 참여자를 확인해 주세요", 400)

        snapshot = self.config.get_snapshot(ck.OUTING_POLICY_KEYS)
        now = self.clock.now()
        outing = Outing(
            outing_id=str(request.start_request_id),
            couple_id=claims.couple_id,
            pseudonym_id=profile.pseudonym_id,
            course_id=course_id,
            course_name=departure.course_name if departure else None,
            bundle_version=request.bundle_version,
            start_request_id=str(request.start_request_id),
            status=OutingStatus.WAITING_PARTNER,
            pacesetter_person_id=request.pacesetter_person_id,
            departure_check=check,
            weather_warning=warning,
            config_version=snapshot.version,
            policy={key: snapshot.values[key] for key in ck.OUTING_POLICY_KEYS},
            requested_at=now,
            starter_person_id=claims.person_id,
        )
        for person_id, tokens in profile.device_tokens.items():
            outing.participants.append(
                Participant(
                    outing_id=outing.outing_id,
                    person_id=person_id,
                    status=ParticipantStatus.INVITED,
                    device_tokens=list(tokens),
                    child_visibility=dict(profile.child_share_settings.get(person_id, {})),
                )
            )
        partners = [p.person_id for p in outing.participants if p.person_id != claims.person_id]
        with self.uow.transaction():
            self.outings.add(outing)
            for record in push_to(outing, partners, NotificationType.PARTNER_JOIN_REQUESTED, now):
                self.outbox.append(record)
        return 201, OutingStartResponse(
            result="CREATED",
            outing_id=outing.outing_id,
            status=outing.status,
            course_id=course_id,
            weather_warning=warning,
            departure_check=check,
            message="배우자 참여를 기다려요",
        )

    def _check_departure(self, course_id: str, bundle_version: int) -> DepartureStatus | None:
        """S-2 조회. 실패 · 차단기 열림이면 None(휴대폰 묶음 판정으로 넘김)."""
        try:
            return self.course_client.check_departure(course_id, bundle_version)
        except DependencyUnavailableError:
            return None

    def _join(self, claims: ParentClaims, outing: Outing, start_request_id: str) -> tuple[int, OutingStartResponse]:
        """진행 중 나들이로 안내.

        시작한 분이 같은 요청 번호로 다시 보내면 처음과 같은 결과(201 CREATED, 멱등),
        다른 요청 번호로 또 시작하면 새로 만들지 않고 JOINED_EXISTING(200),
        배우자면 참여 처리 + 시작한 분에게 알림.
        """
        with self.uow.transaction():
            locked = self.outings.get(outing.outing_id, for_update=True) or outing
            if locked.starter_person_id == claims.person_id:
                if locked.start_request_id == start_request_id:
                    return 201, self._start_response("CREATED", locked, "배우자 참여를 기다려요")
                return 200, self._start_response("JOINED_EXISTING", locked, "이미 시작한 나들이가 있어요")
            if locked.status == OutingStatus.WAITING_PARTNER and locked.participant(claims.person_id) is not None:
                locked.status = status_after_join(locked.status)
                self.outings.save(locked)
                starters = [p.person_id for p in locked.participants if p.person_id != claims.person_id]
                for record in push_to(locked, starters, NotificationType.PARTNER_JOINED, self.clock.now()):
                    self.outbox.append(record)
        return 200, self._start_response("JOINED_EXISTING", locked, "배우자가 먼저 시작했어요")

    @staticmethod
    def _start_response(result: str, outing: Outing, message: str) -> OutingStartResponse:
        """기존 나들이 기준 시작 응답."""
        return OutingStartResponse(
            result=result,  # type: ignore[arg-type]
            outing_id=outing.outing_id,
            status=outing.status,
            course_id=outing.course_id,
            weather_warning=outing.weather_warning,
            departure_check=outing.departure_check,
            message=message,
        )

    def invitations(self, claims: ParentClaims) -> PendingInvitationListResponse:
        """나에게 온 참여 대기 요청."""
        items = [
            PendingInvitation(
                outing_id=o.outing_id,
                course_id=o.course_id,
                course_name=o.course_name,
                requested_at=o.requested_at,
                weather_warning=o.weather_warning,
            )
            for o in self.outings.list_invitations(claims.person_id)
            if o.couple_id == claims.couple_id and o.starter_person_id != claims.person_id
        ]
        return PendingInvitationListResponse(invitations=items)

    def ready(self, claims: ParentClaims, outing_id: str, request: OutingReadyRequest) -> OutingReadyResponse:
        """준비(위치 동의 · 권한) 저장. 두 분 모두 준비되면 같은 시작 시각으로 함께 시작."""
        now = self.clock.now()
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None:
                raise not_found()
            me = outing.participant(claims.person_id)
            if me is None or outing.couple_id != claims.couple_id:
                raise forbidden()
            if outing.status not in (OutingStatus.WAITING_PARTNER, OutingStatus.WAITING_READY):
                return self._ready_response(outing, "이미 함께 걷고 있어요")
            me.location_consent_version = request.location_consent_version
            me.permissions_granted = request.permissions_granted
            me.location_visible_to_partner = request.location_visible_to_partner
            if request.permissions_granted:
                me.status = ParticipantStatus.READY
                me.ready_at = now
            self.audit.append(
                LocationAuditEntry(
                    now,
                    me.person_id,
                    AuditKind.LOCATION_CONSENT,
                    outing.outing_id,
                    {
                        "consent_version": request.location_consent_version,
                        "permissions_granted": request.permissions_granted,
                    },
                )
            )
            if all_ready(outing):
                self._begin(outing, now)
            self.outings.save(outing)
        message = "함께 걷기를 시작해요" if outing.status == OutingStatus.IN_PROGRESS else "배우자 준비를 기다려요"
        return self._ready_response(outing, message)

    def _begin(self, outing: Outing, now: datetime) -> None:
        """두 분 같은 시작 시각 · 설정 판으로 시작, 확인자료 · 시작 알림 기록."""
        outing.status = OutingStatus.IN_PROGRESS
        outing.started_at = now
        for p in outing.participants:
            p.status = ParticipantStatus.WALKING
            p.last_activity_at = now
            self.audit.append(LocationAuditEntry(now, p.person_id, AuditKind.COLLECTION_START, outing.outing_id))
            if p.location_visible_to_partner:
                self.audit.append(LocationAuditEntry(now, p.person_id, AuditKind.VISIBLE_TO_PARTNER, outing.outing_id))
        everyone = [p.person_id for p in outing.participants]
        for record in push_to(outing, everyone, NotificationType.OUTING_STARTED, now):
            self.outbox.append(record)

    def _ready_response(self, outing: Outing, message: str) -> OutingReadyResponse:
        """준비 응답(시작했으면 시작 시각 · 설정 판 · 위치 주기)."""
        started = outing.status == OutingStatus.IN_PROGRESS
        return OutingReadyResponse(
            outing_id=outing.outing_id,
            status=outing.status,
            started_at=outing.started_at if started else None,
            config_version=outing.config_version if started else None,
            location_interval_seconds=outing.policy_int(ck.LOCATION_INTERVAL_SECONDS) if started else None,
            message=message,
        )

    def status(self, claims: ParentClaims, outing_id: str) -> OutingStatusResponse:
        """나들이 상태 조회(다른 부부 나들이는 404)."""
        outing = self.outings.get(outing_id)
        if outing is None or outing.couple_id != claims.couple_id:
            raise not_found()
        views: list[OutingParticipantView] = []
        for p in outing.participants:
            relation = "ME" if p.person_id == claims.person_id else "PARTNER"
            last_location = None
            if relation == "ME" or p.location_visible_to_partner:
                point = self.location_store.latest_point(outing.outing_id, p.person_id)
                last_location = point.recorded_at if point else None
            views.append(
                OutingParticipantView(
                    relation=relation,  # type: ignore[arg-type]
                    status=p.status,
                    ready_at=p.ready_at,
                    location_visible_to_partner=p.location_visible_to_partner,
                    last_location_at=last_location,
                )
            )
        finished = [p.finished_at for p in outing.participants if p.finished_at is not None]
        updated = max(
            [t for t in [outing.requested_at, outing.started_at, outing.ended_at] if t is not None]
            + [t for p in outing.participants for t in (p.ready_at, p.finished_at) if t is not None]
        )
        return OutingStatusResponse(
            outing_id=outing.outing_id,
            course_id=outing.course_id,
            course_name=outing.course_name,
            status=outing.status,
            bundle_version=outing.bundle_version,
            config_version=outing.config_version,
            weather_warning=outing.weather_warning,
            started_at=outing.started_at,
            finished_at=outing.ended_at or (max(finished) if finished else None),
            participants=views,
            updated_at=updated,
        )
