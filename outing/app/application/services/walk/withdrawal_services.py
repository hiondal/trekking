"""위치 동의 철회 · 탈퇴 사건(E-2) · 운영자 위치 요청 · 매일 밤 위치 삭제(UFR-WALK-320, AFR-MEMB-010)."""

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from app.application.models.common import AdminClaims, OutingError, forbidden, invalid
from app.application.models.events import COUPLE_CONSENT_WITHDRAWN
from app.application.models.walk import AdminLocationRequest, AdminLocationResult
from app.application.ports import (
    AdminActionLogPort,
    ClockPort,
    ConfigPort,
    LocationAuditPort,
    LocationStorePort,
    OutingRepositoryPort,
    ProcessedEventPort,
    SchedulePort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import new_id
from app.application.services.walk.location_services import LocationRetentionService
from app.domain.entities import kst_date
from app.domain.walk.entities import AdminActionEntry, LocationAuditEntry, ScheduleJob
from app.domain.walk.enums import AdminRequestType, AuditKind, ScheduleKind, WithdrawalType
from app.domain.walk.retention_rules import affects_location, expires_on

logger = logging.getLogger(__name__)

RIGHTS_HANDLER_ROLE = "RIGHTS_HANDLER"


@dataclass
class LocationWithdrawalService:
    """한 사람 위치 수집 멈춤 · 철회 표시 · 위치 기록 삭제(추억 기록은 남김, R-10)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    location_store: LocationStorePort
    audit: LocationAuditPort
    schedules: SchedulePort
    config: ConfigPort
    clock: ClockPort

    def stop_and_mark(self, person_id: str, now: datetime, detail: dict[str, Any]) -> None:
        """진행 중 수집 멈춤 + 철회 표시 + 확인자료 '동의 철회' + 삭제 예약(현재 트랜잭션 안)."""
        participations = self.outings.list_participations(person_id, open_only=False)
        for outing in participations:
            p = outing.participant(person_id)
            if p is None:
                continue
            changed = False
            if p.consent_withdrawn_at is None:
                p.consent_withdrawn_at = now
                changed = True
            if p.collection_stopped_at is None and outing.status.is_open:
                p.collection_stopped_at = now
                changed = True
            if changed:
                self.outings.save(outing)
        latest = participations[0].outing_id if participations else None
        self.audit.append(LocationAuditEntry(now, person_id, AuditKind.CONSENT_WITHDRAWN, latest, detail, True))
        if latest is not None:
            self.schedules.add(ScheduleJob(new_id(), ScheduleKind.RETENTION_DELETE, latest, now, person_id=person_id))

    def delete_points(self, person_id: str, now: datetime, detail: dict[str, Any]) -> int:
        """그 사람 위치 점 묶음 반복 삭제 + 확인자료 '파기'."""
        batch = self.config.get_snapshot([ck.LOCATION_DELETE_BATCH_SIZE]).int_value(ck.LOCATION_DELETE_BATCH_SIZE)
        deleted = self.location_store.delete_by_person(person_id, batch)
        with self.uow.transaction():
            self.audit.append(
                LocationAuditEntry(
                    now, person_id, AuditKind.DESTROYED, None, {**detail, "deleted_points": deleted}, True
                )
            )
        return deleted


@dataclass
class ConsentWithdrawnHandler:
    """E-2 CoupleConsentWithdrawn 소비(구독 대기열)."""

    uow: UnitOfWorkPort
    processed: ProcessedEventPort
    outings: OutingRepositoryPort
    withdrawal: LocationWithdrawalService
    clock: ClockPort

    def handle(self, event: dict[str, Any]) -> str:
        """이미 처리했으면 건너뜀. 처음이면 멈춤 · 표시 · 예약 · 처리 완료를 한 트랜잭션으로, 뒤이어 위치 삭제.

        예외: 계약(회원 yaml E-2)의 필수 칸(couple_id · withdrawal_type)이 없거나 철회 종류가 6종 밖이면
        KeyError · ValueError(삭제하지 않고 다시 받게 둠 → 최대 수신 횟수 뒤 DLQ).
        조용히 넘기면 위치 삭제가 빠지므로 막음.
        """
        event_id = str(event["event_id"])
        couple_id = str(event["couple_id"])
        withdrawal_type = WithdrawalType(str(event["withdrawal_type"])).value
        now = self.clock.now()
        targets: list[str] = []
        with self.uow.transaction():
            if self.processed.is_processed(event_id):
                return "ACKED"
            if affects_location(withdrawal_type):
                target = event.get("target_person_id")
                if target:
                    targets = [str(target)]
                else:
                    targets = self._couple_people(couple_id)
                detail = {"event_id": event_id, "withdrawal_type": withdrawal_type}
                for person_id in targets:
                    self.withdrawal.stop_and_mark(person_id, now, detail)
            self.processed.mark_processed(event_id, str(event.get("event_type", COUPLE_CONSENT_WITHDRAWN)), now)
        for person_id in targets:
            self.withdrawal.delete_points(person_id, now, {"event_id": event_id})
        return "ACKED"

    def _couple_people(self, couple_id: str) -> list[str]:
        """대상 사람이 없으면 부부 두 분 모두(진행 중 · 지난 나들이 참여자)."""
        return self.outings.people_of_couple(couple_id)


@dataclass
class RetentionDeleteJobService:
    """RETENTION_DELETE 예약 처리(E-2 삭제 재시도 보장)."""

    uow: UnitOfWorkPort
    schedules: SchedulePort
    withdrawal: LocationWithdrawalService
    clock: ClockPort

    def run_due(self, limit: int) -> int:
        """만기 삭제 예약마다 그 사람 점을 지우고 예약을 닫음."""
        now = self.clock.now()
        with self.uow.transaction():
            jobs = self.schedules.fetch_due(ScheduleKind.RETENTION_DELETE, now, limit)
            for job in jobs:
                self.schedules.mark_done(job.job_id)
        for job in jobs:
            if job.person_id:
                self.withdrawal.delete_points(job.person_id, now, {"job_id": job.job_id})
        return len(jobs)


@dataclass
class AdminLocationService:
    """운영자 위치 권리 요청 처리(RIGHTS_HANDLER 역할만)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    location_store: LocationStorePort
    admin_log: AdminActionLogPort
    audit: LocationAuditPort
    withdrawal: LocationWithdrawalService
    config: ConfigPort
    clock: ClockPort

    def process(self, claims: AdminClaims, request: AdminLocationRequest) -> AdminLocationResult:
        """조작 기록을 먼저 남기고 요청 종류별 처리, 끝에 확인자료."""
        if RIGHTS_HANDLER_ROLE not in claims.roles:
            raise forbidden("이 요청을 처리할 권한이 없어요")
        kind = AdminRequestType(request.request_type)
        self._validate(kind, request)
        now = self.clock.now()
        outing_id = str(request.outing_id) if request.outing_id else None
        with self.uow.transaction():
            self.admin_log.append(
                AdminActionEntry(
                    now,
                    claims.operator_id,
                    kind.value,
                    request.rights_request_id,
                    request.person_id,
                    outing_id,
                    request.base_date,
                )
            )
        detail = {"rights_request_id": request.rights_request_id, "operator_id": claims.operator_id}
        count = 0
        person = request.person_id or ""
        if kind == AdminRequestType.DELETE_LOCATION_HISTORY:
            count = self.withdrawal.delete_points(person, now, detail)
        elif kind == AdminRequestType.WITHDRAW_LOCATION_CONSENT:
            with self.uow.transaction():
                self.withdrawal.stop_and_mark(person, now, detail)
            count = self.withdrawal.delete_points(person, now, detail)
        elif kind == AdminRequestType.DISABLE_MEMORY_MAP:
            count = self._disable_memory_map(person, outing_id or "", now, detail)
        else:
            count = self._bulk_delete(request.base_date or kst_date(now), now, detail)
        return AdminLocationResult(
            request_type=kind.value,
            rights_request_id=request.rights_request_id,
            processed_count=count,
            processed_at=now,
        )

    @staticmethod
    def _validate(kind: AdminRequestType, request: AdminLocationRequest) -> None:
        """요청 종류별 필수 값 확인."""
        if (
            kind
            in (
                AdminRequestType.DELETE_LOCATION_HISTORY,
                AdminRequestType.WITHDRAW_LOCATION_CONSENT,
                AdminRequestType.DISABLE_MEMORY_MAP,
            )
            and not request.person_id
        ):
            raise invalid("person_id", "required")
        if kind == AdminRequestType.DISABLE_MEMORY_MAP and request.outing_id is None:
            raise invalid("outing_id", "required")
        if kind == AdminRequestType.BULK_DELETE_EXPIRED and request.base_date is None:
            raise invalid("base_date", "required")

    def _disable_memory_map(self, person_id: str, outing_id: str, now: datetime, detail: dict[str, Any]) -> int:
        """추억 지도 동의를 끄고 그 사람 · 그 나들이 점 만료일을 종료 뒤 90일로 되돌림."""
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            p = outing.participant(person_id) if outing else None
            if outing is None or p is None:
                raise OutingError("OUTING_NOT_FOUND", "나들이를 찾을 수 없어요", 404)
            p.memory_map_consented_at = None
            self.outings.save(outing)
            self.audit.append(
                LocationAuditEntry(
                    now, person_id, AuditKind.LOCATION_CONSENT, outing_id, {**detail, "memory_map": False}
                )
            )
        days = self.config.get_snapshot([ck.LOCATION_RETENTION_DAYS]).int_value(ck.LOCATION_RETENTION_DAYS)
        base = outing.ended_at or outing.started_at or outing.requested_at
        return self.location_store.set_expiry(outing_id, person_id, expires_on(base, days))

    def _bulk_delete(self, base_date: date, now: datetime, detail: dict[str, Any]) -> int:
        """기준일보다 만료일이 지난 위치만 삭제(추억 지도 동의분은 만료일이 늦어 남음)."""
        return purge_expired_points(self.uow, self.location_store, self.audit, self.config, base_date, now, detail)


def purge_expired_points(
    uow: UnitOfWorkPort,
    location_store: LocationStorePort,
    audit: LocationAuditPort,
    config: ConfigPort,
    before: date,
    now: datetime,
    detail: dict[str, Any],
) -> int:
    """만료 묶음(사람, 나들이)마다 묶음 삭제 + 확인자료 '파기'. 지운 점 수 반환."""
    batch = config.get_snapshot([ck.LOCATION_DELETE_BATCH_SIZE]).int_value(ck.LOCATION_DELETE_BATCH_SIZE)
    total = 0
    while True:
        groups = location_store.expired_groups(before, batch)
        if not groups:
            return total
        for person_id, outing_id, _ in groups:
            deleted = location_store.delete_expired(person_id, outing_id, before, batch)
            total += deleted
            with uow.transaction():
                audit.append(
                    LocationAuditEntry(
                        now,
                        person_id,
                        AuditKind.DESTROYED,
                        outing_id,
                        {**detail, "deleted_points": deleted, "before": before.isoformat()},
                    )
                )


@dataclass
class LocationNightlyService:
    """매일 밤 위치 정리: 만료일 확정 보충 → 만료 점 삭제 → 앞 달 파티션 만들기."""

    uow: UnitOfWorkPort
    location_store: LocationStorePort
    audit: LocationAuditPort
    retention: LocationRetentionService
    config: ConfigPort
    clock: ClockPort

    def run_once(self) -> dict[str, int]:
        """한 번 실행, 단계별 처리 수 반환."""
        now = self.clock.now()
        snap = self.config.get_snapshot([ck.WORKER_BATCH_SIZE, ck.LOCATION_PARTITION_MONTHS_AHEAD])
        finalized = self.retention.finalize_recent(now, snap.int_value(ck.WORKER_BATCH_SIZE))
        deleted = purge_expired_points(
            self.uow, self.location_store, self.audit, self.config, kst_date(now), now, {"job": "nightly"}
        )
        created = self.location_store.ensure_partitions(
            snap.int_value(ck.LOCATION_PARTITION_MONTHS_AHEAD), kst_date(now)
        )
        return {"finalized": finalized, "deleted": deleted, "partitions_created": len(created)}
