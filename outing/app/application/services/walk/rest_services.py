"""쉬어가자 알림 · '우리 쉼' 신호 · 쉼 시작 · 미확인 재알림 유스케이스(UFR-WALK-050a ~ 170)."""

from dataclasses import dataclass

from app.application.models.common import ParentClaims, forbidden, not_found
from app.application.models.events import REST_STARTED
from app.application.models.walk import (
    RestAlertAcceptedResponse,
    RestAlertAckRequest,
    RestAlertAckResponse,
    RestAlertRequest,
    RestSignalRequest,
    RestSignalResponse,
    RestStartAcceptedResponse,
    RestStartRequest,
)
from app.application.ports import (
    AlertRepositoryPort,
    ClockPort,
    OutboxPort,
    OutingRepositoryPort,
    SchedulePort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import inner_event, iso, new_id, push_to
from app.domain.entities import to_utc
from app.domain.walk.alert_rules import alert_recipients, needs_reminder, reminder_due_at, status_after_ack
from app.domain.walk.entities import Rest, RestAlert, RestSignal, ScheduleJob
from app.domain.walk.enums import AlertStatus, NotificationType, ScheduleKind, SignalResult
from app.domain.walk.messages import rest_signal_message
from app.domain.walk.outing_rules import is_closed
from app.domain.walk.signal_rules import decide_signal, delayed_minutes


@dataclass
class RestAlertService:
    """쉬어가자 알림 접수 · 확인."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    alerts: AlertRepositoryPort
    schedules: SchedulePort
    outbox: OutboxPort
    clock: ClockPort

    def submit(
        self, claims: ParentClaims, outing_id: str, request: RestAlertRequest
    ) -> tuple[int, RestAlertAcceptedResponse]:
        """새 알림이면 알림 · 미확인 예약 · 상대 푸시를 한 번에 저장(202), 같은 번호면 200 duplicate."""
        now = self.clock.now()
        decided = to_utc(request.decided_at)
        with self.uow.transaction():
            outing = self.outings.get(outing_id)
            if outing is None or outing.couple_id != claims.couple_id or outing.participant(claims.person_id) is None:
                raise not_found()
            if self.alerts.get(request.alert_id) is not None:
                return 200, RestAlertAcceptedResponse(alert_id=request.alert_id, duplicate=True)
            alert = RestAlert(
                request.alert_id, outing_id, request.rest_stop_id, request.target, AlertStatus.SENT, decided
            )
            if not self.alerts.add(alert):
                return 200, RestAlertAcceptedResponse(alert_id=request.alert_id, duplicate=True)
            minutes = outing.policy_int(ck.REST_ALERT_REMINDER_MINUTES)
            self.schedules.add(
                ScheduleJob(
                    new_id(),
                    ScheduleKind.UNCONFIRMED_ALERT,
                    outing_id,
                    reminder_due_at(decided, minutes),
                    ref_id=request.alert_id,
                )
            )
            delay = delayed_minutes(decided, now)
            data = {"alert_id": request.alert_id, "rest_stop_id": request.rest_stop_id, "delayed_minutes": delay}
            for record in push_to(
                outing, alert_recipients(outing, request.target), NotificationType.REST_ALERT, now, data=data
            ):
                self.outbox.append(record)
        return 202, RestAlertAcceptedResponse(alert_id=request.alert_id, duplicate=False, delayed_minutes=delay)

    def acknowledge(
        self, claims: ParentClaims, outing_id: str, alert_id: str, request: RestAlertAckRequest
    ) -> RestAlertAckResponse:
        """확인: 상태 ACKNOWLEDGED(이미 재알림이면 유지) + 미확인 예약 취소."""
        with self.uow.transaction():
            outing = self.outings.get(outing_id)
            if outing is None or outing.couple_id != claims.couple_id:
                raise not_found()
            alert = self.alerts.get(alert_id, for_update=True)
            if alert is None or alert.outing_id != outing_id:
                raise not_found()
            new_status = status_after_ack(alert.status)
            if new_status != alert.status or alert.acknowledged_at is None:
                self.alerts.update_status(alert_id, new_status, to_utc(request.acknowledged_at))
            self.schedules.cancel(outing_id, ScheduleKind.UNCONFIRMED_ALERT, ref_id=alert_id)
        return RestAlertAckResponse(alert_id=alert_id, status=new_status)


@dataclass
class UnconfirmedAlertService:
    """5분 미확인 재알림 예약 처리(작업자)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    alerts: AlertRepositoryPort
    schedules: SchedulePort
    outbox: OutboxPort
    clock: ClockPort

    def run_due(self, limit: int) -> int:
        """만기 예약을 잠가 가져와 예약마다 재알림 판정, 처리한 예약 수 반환."""
        now = self.clock.now()
        with self.uow.transaction():
            jobs = self.schedules.fetch_due(ScheduleKind.UNCONFIRMED_ALERT, now, limit)
            for job in jobs:
                alert = self.alerts.get(job.ref_id or "", for_update=True)
                outing = self.outings.get(job.outing_id)
                if alert is not None and outing is not None and needs_reminder(alert, outing.status):
                    self.alerts.update_status(alert.alert_id, AlertStatus.RESENT, now)
                    everyone = [p.person_id for p in outing.participants]
                    for record in push_to(
                        outing,
                        everyone,
                        NotificationType.REST_ALERT_REMINDER,
                        now,
                        data={"alert_id": alert.alert_id, "rest_stop_id": alert.rest_stop_id},
                    ):
                        self.outbox.append(record)
                self.schedules.mark_done(job.job_id)
        return len(jobs)


@dataclass
class RestSignalService:
    """'우리 쉼' 신호(누른 사람 · 까닭 저장 없음, NFR-C05)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    outbox: OutboxPort
    clock: ClockPort

    def send(self, claims: ParentClaims, outing_id: str, request: RestSignalRequest) -> tuple[int, RestSignalResponse]:
        """중복 · 닫힘 · 묶음이면 200, 새 신호면 신호 행 + 두 휴대폰 같은 문구 푸시(202)."""
        now = self.clock.now()
        signal_id = str(request.signal_id)
        pressed = to_utc(request.pressed_at)
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.couple_id != claims.couple_id:
                raise not_found()
            if outing.participant(claims.person_id) is None:
                raise forbidden()
            if self.outings.find_signal(signal_id) is not None:
                return 200, RestSignalResponse(
                    signal_id=signal_id, result=SignalResult.DUPLICATE, message="이미 보냈어요"
                )
            if is_closed(outing):
                return 200, RestSignalResponse(
                    signal_id=signal_id, result=SignalResult.OUTING_CLOSED, message="나들이가 끝나 보내지 않았어요"
                )
            last = self.outings.last_signal(outing_id)
            result = decide_signal(
                last.pressed_at if last else None, pressed, outing.policy_int(ck.REST_SIGNAL_BUNDLE_SECONDS)
            )
            if result == SignalResult.BUNDLED:
                return 200, RestSignalResponse(
                    signal_id=signal_id, result=result, message="방금 보낸 신호와 함께 전했어요"
                )
            self.outings.add_signal(RestSignal(signal_id, outing_id, pressed, now))
            delay = delayed_minutes(pressed, now)
            text = rest_signal_message(request.distance_to_rest_meters)
            everyone = [p.person_id for p in outing.participants]
            for record in push_to(
                outing,
                everyone,
                NotificationType.REST_SIGNAL,
                now,
                message=text,
                data={"signal_id": signal_id, "delayed_minutes": delay},
            ):
                self.outbox.append(record)
        return 202, RestSignalResponse(
            signal_id=signal_id, result=SignalResult.SENT, delayed_minutes=delay, message=text
        )


@dataclass
class RestService:
    """쉼 시작 기록(응원 열림 · 포인트는 안쪽 사건으로)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    outbox: OutboxPort
    clock: ClockPort

    def start(self, claims: ParentClaims, outing_id: str, request: RestStartRequest) -> RestStartAcceptedResponse:
        """처음이면 쉼 + RestStarted 사건(한 트랜잭션), 같은 쉼이면 duplicate=true."""
        now = self.clock.now()
        started = to_utc(request.started_at)
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.couple_id != claims.couple_id or outing.participant(claims.person_id) is None:
                raise not_found()
            rest = Rest(request.rest_id, outing_id, claims.person_id, request.rest_stop_id, started)
            if not self.outings.add_rest(rest):
                return RestStartAcceptedResponse(rest_id=request.rest_id, duplicate=True)
            me = outing.participant(claims.person_id)
            if (
                me is not None
                and me.status.is_active
                and (me.last_activity_at is None or started > me.last_activity_at)
            ):
                me.last_activity_at = started
                self.outings.save(outing)
            self.outbox.append(
                inner_event(
                    REST_STARTED,
                    {
                        "outing_id": outing_id,
                        "couple_id": outing.couple_id,
                        "rest_id": request.rest_id,
                        "person_id": claims.person_id,
                        "rest_stop_id": request.rest_stop_id,
                        "started_at": iso(started),
                    },
                    now,
                )
            )
        return RestStartAcceptedResponse(rest_id=request.rest_id, duplicate=False)
