"""마침 · 무응답 질문 · 무응답 중단 유스케이스(UFR-WALK-180 ~ 200, 230)."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application.models.common import OutingError, ParentClaims, not_found
from app.application.models.events import WALK_ENDED, WALK_STOPPED
from app.application.models.walk import OutingFinishRequest, OutingFinishResponse, StillWalkingResponse
from app.application.ports import (
    ClockPort,
    ConfigPort,
    LocationAuditPort,
    OutboxPort,
    OutingRepositoryPort,
    SchedulePort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import inner_event, iso, new_id, push_to
from app.application.services.walk.location_services import LocationRetentionService
from app.domain.entities import MeasuredRecord, to_utc
from app.domain.walk.entities import LocationAuditEntry, Outing, ScheduleJob
from app.domain.walk.enums import (
    AuditKind,
    FinishType,
    NotificationType,
    OutingStatus,
    ParticipantStatus,
    ScheduleKind,
)
from app.domain.walk.finish_rules import close_outcome
from app.domain.walk.inactivity_rules import inactivity_cutoff, is_inactive
from app.domain.walk.outing_rules import is_closed

logger = logging.getLogger(__name__)

OPEN_JOB_KINDS = [ScheduleKind.UNCONFIRMED_ALERT, ScheduleKind.NO_RESPONSE_STOP]


@dataclass
class OutingCloser:
    """참여자 마침 · 중단 뒤 나들이 닫힘 처리(같은 트랜잭션 안에서 호출)."""

    outings: OutingRepositoryPort
    schedules: SchedulePort
    outbox: OutboxPort

    def close_if_done(self, outing: Outing, now: datetime) -> bool:
        """모두 마침 · 중단이면 종료 · 대기 예약 취소 · WalkEnded(또는 WalkStopped) 기록."""
        outcome = close_outcome(outing.participants)
        if not outcome.closed:
            return False
        outing.status = outcome.outing_status
        outing.ended_at = now
        self.schedules.cancel_all(outing.outing_id, OPEN_JOB_KINDS)
        event_type = WALK_ENDED if outcome.outing_status == OutingStatus.ENDED else WALK_STOPPED
        rest_count = sum(len(self.outings.rests_of(outing.outing_id, p.person_id)) for p in outing.participants)
        self.outbox.append(
            inner_event(
                event_type,
                {
                    "outing_id": outing.outing_id,
                    "started_at": iso(outing.started_at or outing.requested_at),
                    "ended_at": iso(now),
                    "completed_to_end": outcome.completed_to_end,
                    "rest_count": rest_count,
                },
                now,
            )
        )
        everyone = [p.person_id for p in outing.participants]
        for record in push_to(outing, everyone, NotificationType.OUTING_FINISHED, now):
            self.outbox.append(record)
        return True


@dataclass
class WalkFinishService:
    """마침(도착 · 중간에 그만)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    audit: LocationAuditPort
    closer: OutingCloser
    retention: LocationRetentionService
    clock: ClockPort

    def finish(self, claims: ParentClaims, outing_id: str, request: OutingFinishRequest) -> OutingFinishResponse:
        """그 사람 수집 멈춤 + 확인자료. 마지막 분이면 나들이 닫힘. 같은 마침 요청은 멱등."""
        now = self.clock.now()
        finished_at = to_utc(request.finished_at)
        request_id = str(request.finish_request_id)
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.couple_id != claims.couple_id:
                raise not_found()
            me = outing.participant(claims.person_id)
            if me is None:
                raise not_found()
            closed_now = False
            if me.finish_request_id != request_id and not me.status.is_closed:
                me.status = ParticipantStatus.FINISHED
                me.finish_request_id = request_id
                me.finish_type = FinishType(request.finish_type)
                me.finished_at = finished_at
                me.collection_stopped_at = finished_at
                if request.measured is not None:
                    me.measured = MeasuredRecord(
                        request.measured.walked_minutes, request.measured.distance_meters, request.measured.rest_count
                    )
                self.audit.append(
                    LocationAuditEntry(
                        now, me.person_id, AuditKind.COLLECTION_STOP, outing_id, {"finish_type": request.finish_type}
                    )
                )
                closed_now = self.closer.close_if_done(outing, now)
                self.outings.save(outing)
        if closed_now:
            self.retention.finalize(outing)
        closed = is_closed(outing)
        return OutingFinishResponse(
            outing_id=outing_id,
            outing_status=outing.status,
            participant_status=me.status,
            outing_closed=closed,
            message="나들이를 마쳤어요" if closed else "배우자가 마칠 때까지 기다려요",
        )


@dataclass
class InactivityCheckService:
    """무응답 질문 · 응답 · 무응답 중단."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    schedules: SchedulePort
    outbox: OutboxPort
    audit: LocationAuditPort
    closer: OutingCloser
    config: ConfigPort
    clock: ClockPort

    def ask_inactive(self, limit: int) -> int:
        """마지막 활동이 기준을 넘은 참여자만 골라 CHECKING + 질문 푸시 + 응답 기다림 예약(대상마다 한 트랜잭션)."""
        now = self.clock.now()
        threshold = self.config.get_snapshot([ck.INACTIVITY_CHECK_MINUTES]).int_value(ck.INACTIVITY_CHECK_MINUTES)
        asked = 0
        for outing_id, person_id in self.outings.list_inactive(inactivity_cutoff(now, threshold), limit):
            with self.uow.transaction():
                outing = self.outings.get(outing_id, for_update=True)
                p = outing.participant(person_id) if outing else None
                if outing is None or p is None or outing.status != OutingStatus.IN_PROGRESS:
                    continue
                if p.status != ParticipantStatus.WALKING:
                    continue
                if not is_inactive(p.last_activity_at, now, outing.policy_int(ck.INACTIVITY_CHECK_MINUTES)):
                    continue
                p.status = ParticipantStatus.CHECKING
                self.outings.save(outing)
                for record in push_to(outing, [person_id], NotificationType.STILL_WALKING_CHECK, now):
                    self.outbox.append(record)
                due = now + timedelta(minutes=outing.policy_int(ck.INACTIVITY_STOP_AFTER_MINUTES))
                self.schedules.add(
                    ScheduleJob(new_id(), ScheduleKind.NO_RESPONSE_STOP, outing_id, due, person_id=person_id)
                )
                asked += 1
        return asked

    def still_walking(self, claims: ParentClaims, outing_id: str) -> StillWalkingResponse:
        """응답: WALKING + 마지막 활동 갱신 + 무응답 중단 예약 취소."""
        now = self.clock.now()
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.couple_id != claims.couple_id:
                raise not_found()
            me = outing.participant(claims.person_id)
            if me is None:
                raise not_found()
            if is_closed(outing) or me.status.is_closed:
                raise OutingError("OUTING_ALREADY_CLOSED", "이미 끝난 나들이예요", 409)
            me.status = ParticipantStatus.WALKING
            me.last_activity_at = now
            self.outings.save(outing)
            self.schedules.cancel(outing_id, ScheduleKind.NO_RESPONSE_STOP, person_id=claims.person_id)
        return StillWalkingResponse(outing_id=outing_id, participant_status=ParticipantStatus.WALKING)

    def stop_unresponsive(self, limit: int) -> int:
        """만기 예약에서 아직 CHECKING인 참여자만 STOPPED + 수집 멈춤 + 확인자료, 나들이가 닫히면 WalkStopped."""
        now = self.clock.now()
        with self.uow.transaction():
            jobs = self.schedules.fetch_due(ScheduleKind.NO_RESPONSE_STOP, now, limit)
            for job in jobs:
                outing = self.outings.get(job.outing_id, for_update=True)
                p = outing.participant(job.person_id or "") if outing else None
                if outing is not None and p is not None and p.status == ParticipantStatus.CHECKING:
                    p.status = ParticipantStatus.STOPPED
                    p.finish_type = FinishType.NO_RESPONSE
                    p.finished_at = now
                    p.collection_stopped_at = now
                    self.audit.append(
                        LocationAuditEntry(
                            now,
                            p.person_id,
                            AuditKind.COLLECTION_STOP,
                            outing.outing_id,
                            {"finish_type": FinishType.NO_RESPONSE.value},
                        )
                    )
                    self.closer.close_if_done(outing, now)
                    self.outings.save(outing)
                self.schedules.mark_done(job.job_id)
        return len(jobs)
