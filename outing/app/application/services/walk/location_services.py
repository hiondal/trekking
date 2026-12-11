"""위치 접수 · 저장 · 멈춤 · 떨어짐 보정 · 통보 · 추억 지도 유스케이스(UFR-WALK-040 ~ 050b, 300 ~ 320)."""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from app.application.models.common import (
    DependencyUnavailableError,
    MalformedMessageError,
    OutingError,
    ParentClaims,
    RecordedResponse,
    forbidden,
    not_found,
    unavailable,
)
from app.application.models.walk import (
    LocationBatchAcceptedResponse,
    LocationBatchRequest,
    LocationNotice,
    LocationNoticeListResponse,
    LocationPauseRequest,
    LocationPauseResponse,
    MemoryMapEnableResponse,
)
from app.application.ports import (
    ClockPort,
    ConfigPort,
    LocationAuditPort,
    LocationQueuePort,
    LocationStorePort,
    OutboxPort,
    OutingRepositoryPort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import iso, push_to
from app.domain.entities import kst_date, to_utc
from app.domain.walk.entities import IncomingLocationPoint, LocationAuditEntry, Outing, StoredLocationPoint
from app.domain.walk.enums import AuditKind, NotificationType, OutingStatus, PauseAction
from app.domain.walk.location_rules import collectable, excluded_from_judgement
from app.domain.walk.outing_rules import is_closed
from app.domain.walk.retention_rules import expires_on
from app.domain.walk.separation_rules import decide_correction

logger = logging.getLogger(__name__)


def _participant_outing(outings: OutingRepositoryPort, claims: ParentClaims, outing_id: str) -> Outing:
    """내 부부 나들이인지 확인(없거나 다른 부부면 404, 참여자 아니면 403)."""
    outing = outings.get(outing_id)
    if outing is None or outing.couple_id != claims.couple_id:
        raise not_found()
    if outing.participant(claims.person_id) is None:
        raise forbidden()
    return outing


@dataclass
class LocationIngestService:
    """위치 묶음 접수(DB를 건드리지 않고 대기열에 넣음)."""

    queue: LocationQueuePort

    def submit(
        self, claims: ParentClaims, outing_id: str, request: LocationBatchRequest
    ) -> LocationBatchAcceptedResponse:
        """대기열 적재 뒤 접수 번호 반환. 대기열 실패면 503(휴대폰이 다시 보냄)."""
        body: dict[str, Any] = {
            "outing_id": outing_id,
            "person_id": claims.person_id,
            "couple_id": claims.couple_id,
            "points": [
                {
                    "seq": p.seq,
                    "recorded_at": iso(to_utc(p.recorded_at)),
                    "lat": p.lat,
                    "lng": p.lng,
                    "accuracy_meters": p.accuracy_meters,
                    "active": p.active,
                }
                for p in request.points
            ],
        }
        try:
            receipt = self.queue.enqueue(body)
        except DependencyUnavailableError as exc:
            raise unavailable("위치를 잠시 뒤 다시 보낼게요") from exc
        return LocationBatchAcceptedResponse(receipt_id=receipt, accepted_count=len(request.points))


@dataclass
class SeparationCorrectionService:
    """떨어짐 보정: 판정 기준 참여자 위치를 배우자 휴대폰에만 조용히 전달(UFR-WALK-050b)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    location_store: LocationStorePort
    outbox: OutboxPort
    audit: LocationAuditPort
    clock: ClockPort

    def evaluate(self, outing_id: str) -> bool:
        """보정이 필요하면 조용한 알림 + 확인자료 '제공' + 마지막 전달 시각을 한 트랜잭션으로 저장."""
        now = self.clock.now()
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.status != OutingStatus.IN_PROGRESS:
                return False
            pacer = outing.participant(outing.pacesetter_person_id)
            partner = outing.partner_of(outing.pacesetter_person_id)
            if pacer is None or partner is None:
                return False
            if not pacer.status.is_active or not partner.status.is_active:
                return False
            if pacer.consent_withdrawn_at or pacer.collection_stopped_at or not pacer.location_visible_to_partner:
                return False
            if any(w.resumed_at is None for w in self.outings.pauses(outing_id, pacer.person_id)):
                return False
            pacer_point = self.location_store.latest_point(outing_id, pacer.person_id)
            partner_point = self.location_store.latest_point(outing_id, partner.person_id)
            decision = decide_correction(
                pacer_point,
                partner_point,
                now=now,
                last_correction_at=outing.last_correction_at,
                threshold_meters=outing.policy_int(ck.SEPARATION_CORRECTION_METERS),
                interval_seconds=outing.policy_int(ck.LOCATION_INTERVAL_SECONDS),
                max_point_age_seconds=outing.policy_int(ck.SEPARATION_MAX_POINT_AGE_SECONDS),
            )
            if not decision.needed or pacer_point is None:
                return False
            data = {
                "target": "PACESETTER",
                "lat": pacer_point.lat,
                "lng": pacer_point.lng,
                "measured_at": iso(pacer_point.recorded_at),
            }
            for record in push_to(
                outing, [partner.person_id], NotificationType.POSITION_CORRECTED, now, silent=True, data=data
            ):
                self.outbox.append(record)
            self.audit.append(
                LocationAuditEntry(
                    now,
                    pacer.person_id,
                    AuditKind.PROVIDED_TO_PARTNER,
                    outing_id,
                    {"recipient": partner.person_id, "distance_meters": round(decision.distance_meters or 0)},
                )
            )
            outing.last_correction_at = now
            self.outings.save(outing)
        return True


def _required_text(message: dict[str, Any], key: str) -> str:
    """비어 있지 않은 문자열 칸을 꺼냄. 없거나 문자열이 아니면 MalformedMessageError."""
    value = message.get(key)
    if not isinstance(value, str) or not value.strip():
        raise MalformedMessageError(f"{key} missing or invalid")
    return value


@dataclass
class LocationSaveService:
    """위치 대기열 소비: 수집 가능한 점만 암호 저장 + 마지막 활동 갱신 + 떨어짐 보정."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    location_store: LocationStorePort
    config: ConfigPort
    correction: SeparationCorrectionService
    clock: ClockPort

    def save_batch(self, message: dict[str, Any]) -> int:
        """한 메시지 저장, 새로 저장한 점 수 반환. DB 오류는 예외로 올려 메시지를 다시 받게 함.

        필수 칸(outing_id · person_id · points)이 없거나 모양이 틀리면 DB를 보기 전에 MalformedMessageError.
        """
        outing_key, person_id = _required_text(message, "outing_id"), _required_text(message, "person_id")
        if not isinstance(message.get("points", []), list):
            raise MalformedMessageError("points must be a list")
        outing = self.outings.get(outing_key)
        if outing is None:
            return 0
        participant = outing.participant(person_id)
        if participant is None:
            return 0
        pauses = self.outings.pauses(outing.outing_id, person_id)
        accuracy_limit = outing.policy_int(ck.LOCATION_ACCURACY_LIMIT_METERS)
        retention_days = self.config.get_snapshot([ck.LOCATION_RETENTION_DAYS]).int_value(ck.LOCATION_RETENTION_DAYS)
        stored: list[StoredLocationPoint] = []
        for raw in message.get("points", []):
            point = IncomingLocationPoint(
                seq=int(raw["seq"]),
                recorded_at=to_utc(datetime.fromisoformat(str(raw["recorded_at"]).replace("Z", "+00:00"))),
                lat=float(raw["lat"]),
                lng=float(raw["lng"]),
                accuracy_meters=float(raw["accuracy_meters"]),
                active=bool(raw.get("active", True)),
            )
            if not collectable(point, participant, outing.started_at, pauses):
                continue
            stored.append(
                StoredLocationPoint(
                    person_id=person_id,
                    outing_id=outing.outing_id,
                    seq=point.seq,
                    recorded_at=point.recorded_at,
                    lat=point.lat,
                    lng=point.lng,
                    accuracy_meters=point.accuracy_meters,
                    active=point.active,
                    excluded_from_judgement=excluded_from_judgement(point.accuracy_meters, accuracy_limit),
                )
            )
        if not stored:
            return 0
        first_day = min(p.recorded_at for p in stored)
        saved = self.location_store.save_points(stored, expires_on(first_day, retention_days))
        latest = max(p.recorded_at for p in stored)
        with self.uow.transaction():
            locked = self.outings.get(outing.outing_id, for_update=True)
            me = locked.participant(person_id) if locked else None
            if locked is not None and me is not None and me.status.is_active:
                if me.last_activity_at is None or latest > me.last_activity_at:
                    me.last_activity_at = latest
                    self.outings.save(locked)
        self.correction.evaluate(outing.outing_id)
        return saved


@dataclass
class LocationPauseService:
    """위치 수집 잠깐 멈춤 · 다시 켜기(UFR-WALK-040)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    audit: LocationAuditPort

    def toggle(self, claims: ParentClaims, outing_id: str, request: LocationPauseRequest) -> LocationPauseResponse:
        """멈춤 구간 저장 + 확인자료 추가(한 트랜잭션)."""
        pressed = to_utc(request.pressed_at)
        with self.uow.transaction():
            outing = self.outings.get(outing_id)
            if outing is None or outing.couple_id != claims.couple_id or outing.participant(claims.person_id) is None:
                raise not_found()
            if request.action == PauseAction.PAUSE:
                changed = self.outings.open_pause(outing_id, claims.person_id, pressed)
                kind, paused, text = AuditKind.PAUSE, True, "위치 기록을 잠깐 멈췄어요"
            else:
                changed = self.outings.close_pause(outing_id, claims.person_id, pressed)
                kind, paused, text = AuditKind.RESUME, False, "위치 기록을 다시 켰어요"
            if changed:
                self.audit.append(LocationAuditEntry(pressed, claims.person_id, kind, outing_id))
        return LocationPauseResponse(paused=paused, message=text)


@dataclass
class LocationRetentionService:
    """나들이 종료 뒤 위치 점 만료일 확정(기본 90일, 추억 지도 동의분 1년)."""

    outings: OutingRepositoryPort
    location_store: LocationStorePort
    config: ConfigPort

    def finalize(self, outing: Outing) -> int:
        """참여자별 만료일을 늦추기만 함(GREATEST), 바뀐 점 수 반환."""
        if outing.ended_at is None:
            return 0
        snap = self.config.get_snapshot([ck.LOCATION_RETENTION_DAYS, ck.LOCATION_MEMORY_MAP_RETENTION_DAYS])
        changed = 0
        for p in outing.participants:
            days = snap.int_value(
                ck.LOCATION_MEMORY_MAP_RETENTION_DAYS if p.memory_map_consented_at else ck.LOCATION_RETENTION_DAYS
            )
            changed += self.location_store.extend_expiry(
                outing.outing_id, p.person_id, expires_on(outing.ended_at, days)
            )
        return changed

    def finalize_recent(self, now: datetime, limit: int) -> int:
        """최근 닫힌 나들이 만료일 다시 확정(종료 뒤 후속 단계 실패 보충)."""
        days = self.config.get_snapshot([ck.LOCATION_RETENTION_DAYS]).int_value(ck.LOCATION_RETENTION_DAYS)
        total = 0
        for outing in self.outings.list_closed_since(now - timedelta(days=days), limit):
            total += self.finalize(outing)
        return total


@dataclass
class LocationNoticeService:
    """위치 보임 통보 조회 · 보임 기록(UFR-WALK-300)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    audit: LocationAuditPort
    clock: ClockPort

    def unseen(self, claims: ParentClaims) -> LocationNoticeListResponse:
        """통보 미표시 닫힌 나들이."""
        notices = [
            LocationNotice(
                outing_id=o.outing_id,
                outing_date=kst_date(o.started_at or o.requested_at),
                message="이날 걸은 동안 배우자에게 내 위치가 보였어요",
            )
            for o in self.outings.list_unseen_notices(claims.person_id)
            if o.couple_id == claims.couple_id
        ]
        return LocationNoticeListResponse(notices=notices)

    def mark_seen(self, claims: ParentClaims, outing_id: str) -> RecordedResponse:
        """참여자 통보 표시함 저장 + 확인자료 '통보 보임'(한 트랜잭션)."""
        now = self.clock.now()
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.couple_id != claims.couple_id:
                raise not_found()
            me = outing.participant(claims.person_id)
            if me is None:
                raise not_found()
            if not me.location_notice_seen:
                me.location_notice_seen = True
                self.outings.save(outing)
                self.audit.append(LocationAuditEntry(now, me.person_id, AuditKind.NOTICE_SEEN, outing_id))
        return RecordedResponse(recorded=True)


@dataclass
class MemoryMapConsentService:
    """추억 지도 1년 남기기 켜기(UFR-WALK-310a)."""

    uow: UnitOfWorkPort
    outings: OutingRepositoryPort
    location_store: LocationStorePort
    config: ConfigPort
    clock: ClockPort

    def enable(self, claims: ParentClaims, outing_id: str) -> MemoryMapEnableResponse:
        """종료한 나들이에서만 켬. 켠 분 위치 점 만료일만 종료 뒤 1년으로 늦춤."""
        now = self.clock.now()
        with self.uow.transaction():
            outing = self.outings.get(outing_id, for_update=True)
            if outing is None or outing.couple_id != claims.couple_id:
                raise not_found()
            me = outing.participant(claims.person_id)
            if me is None:
                raise not_found()
            if not is_closed(outing) or outing.ended_at is None:
                raise OutingError("OUTING_NOT_CLOSED", "나들이를 마친 뒤 켤 수 있어요", 409)
            if me.memory_map_consented_at is None:
                me.memory_map_consented_at = now
                self.outings.save(outing)
        days = self.config.get_snapshot([ck.LOCATION_MEMORY_MAP_RETENTION_DAYS]).int_value(
            ck.LOCATION_MEMORY_MAP_RETENTION_DAYS
        )
        until: date = expires_on(outing.ended_at, days)
        self.location_store.extend_expiry(outing_id, claims.person_id, until)
        return MemoryMapEnableResponse(
            outing_id=outing_id, retention_until=until, message="1년 동안 추억 지도를 남겨요"
        )
