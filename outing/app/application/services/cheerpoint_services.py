"""자녀 응원 · 응원 열림 · 포인트 적립 · 조회 유스케이스(UFR-WALK-330, 250 · 260)."""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.application.models.cheerpoint import (
    CheerSendRequest,
    CheerSendResponse,
    PointHistoryItem,
    PointHistoryResponse,
    RestCheerResponse,
)
from app.application.models.common import ChildLinkClaims, OutingError, ParentClaims, invalid, not_found
from app.application.models.record import CheerItem
from app.application.ports import (
    CheerRepositoryPort,
    ClockPort,
    ConfigPort,
    OutboxPort,
    OutingRepositoryPort,
    PointLedgerPort,
    ProcessedEventPort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.record.memory_query_service import cheer_text
from app.application.services.support import new_id, push_to
from app.domain.cheerpoint.cheer_rules import can_open, child_allowed, within_pending_limit
from app.domain.cheerpoint.entities import Cheer, PointEntry
from app.domain.cheerpoint.enums import CheerStatus, PointReason
from app.domain.cheerpoint.point_rules import decide_points, unique_key
from app.domain.entities import to_utc
from app.domain.walk.enums import NotificationType

logger = logging.getLogger(__name__)

REASON_POINT_KEYS = {
    PointReason.CHILD_CHEER: ck.POINT_CHILD_CHEER,
    PointReason.WALK_REVIEW: ck.POINT_WALK_REVIEW,
    PointReason.PHOTO: ck.POINT_PHOTO,
}


@dataclass
class PointAccrualService:
    """포인트 적립((나들이, 사유) 또는 (나들이, 쉼 번호) 1회, 한도 넘는 몫 0점). 트랜잭션 안에서 호출."""

    points: PointLedgerPort
    config: ConfigPort
    clock: ClockPort

    def accrue(self, couple_id: str, outing_id: str, reason: PointReason, rest_id: str | None = None) -> int | None:
        """요약 표 행 잠금 뒤 적립, 적립 점수 반환(중복이면 None)."""
        snap = self.config.get_snapshot([REASON_POINT_KEYS[reason], ck.POINT_OUTING_CAP])
        now = self.clock.now()
        self.points.lock_summary(couple_id, now)
        decision = decide_points(
            self.points.earned_in_outing(outing_id),
            snap.int_value(REASON_POINT_KEYS[reason]),
            snap.int_value(ck.POINT_OUTING_CAP),
        )
        entry = PointEntry(
            new_id(),
            couple_id,
            outing_id,
            reason,
            unique_key(outing_id, reason, rest_id),
            decision.points,
            decision.capped,
            now,
        )
        return decision.points if self.points.add_entry(entry) else None

    def handle_posted(self, event: dict[str, Any], processed: ProcessedEventPort, uow: UnitOfWorkPort) -> bool:
        """ReviewPosted · PhotoPosted 소비(이미 처리했으면 건너뜀)."""
        event_id = str(event["event_id"])
        with uow.transaction():
            if processed.is_processed(event_id):
                return False
            self.accrue(str(event["couple_id"]), str(event["outing_id"]), PointReason(str(event["reason"])))
            processed.mark_processed(event_id, str(event["event_type"]), self.clock.now())
        return True


@dataclass
class CheerSendService:
    """자녀 응원 미리 보내기(링크 열쇠 클레임만 사용, 회원 DB 조회 없음)."""

    uow: UnitOfWorkPort
    cheers: CheerRepositoryPort
    config: ConfigPort

    def send(self, claims: ChildLinkClaims, request: CheerSendRequest) -> tuple[int, CheerSendResponse]:
        """수락한 부모님만, 같은 요청 번호면 200, 대기 한도면 409, 저장 가능이면 201."""
        if not request.preset_phrase_id and not request.message:
            raise invalid("message", "preset_phrase_id or message required")
        if request.recipient_parent_id not in claims.accepted_parent_ids:
            raise OutingError("PARENT_NOT_ACCEPTED", "응원을 받을 수 있는 부모님이 아니에요", 403)
        limit = self.config.get_snapshot([ck.CHEER_PENDING_LIMIT]).int_value(ck.CHEER_PENDING_LIMIT)
        with self.uow.transaction():
            existing = self.cheers.find_by_request(str(request.request_id))
            if existing is not None:
                return 200, CheerSendResponse(cheer_id=existing.cheer_id, message="이미 저장된 응원이에요")
            pending = self.cheers.count_pending(claims.couple_id, request.recipient_parent_id)
            if not within_pending_limit(pending, limit):
                raise OutingError("CHEER_LIMIT_EXCEEDED", "기다리는 응원이 많아요. 다음 나들이 뒤에 보내 주세요", 409)
            cheer = Cheer(
                new_id(),
                str(request.request_id),
                claims.couple_id,
                claims.child_id,
                request.sender_title,
                request.recipient_parent_id,
                request.preset_phrase_id,
                request.message,
                CheerStatus.PENDING,
            )
            self.cheers.add(cheer)
        return 201, CheerSendResponse(cheer_id=cheer.cheer_id, message="다음 쉼에서 응원이 열려요")


@dataclass
class CheerOpenService:
    """RestStarted 소비: 쉼에서 응원 열림 + CHILD_CHEER 포인트 + 처리 완료(한 트랜잭션)."""

    uow: UnitOfWorkPort
    processed: ProcessedEventPort
    outings: OutingRepositoryPort
    cheers: CheerRepositoryPort
    accrual: PointAccrualService
    outbox: OutboxPort
    clock: ClockPort

    def handle(self, event: dict[str, Any]) -> bool:
        """처음 처리면 True."""
        event_id = str(event["event_id"])
        now = self.clock.now()
        with self.uow.transaction():
            if self.processed.is_processed(event_id):
                return False
            self._open(event, now)
            self.processed.mark_processed(event_id, str(event["event_type"]), now)
        return True

    def _open(self, event: dict[str, Any], now: datetime) -> None:
        """수락(응원 받기 켬)한 자녀의 가장 오래된 대기 응원 1건을 간격 규칙에 맞으면 엶."""
        outing = self.outings.get(str(event["outing_id"]))
        person_id = str(event["person_id"])
        participant = outing.participant(person_id) if outing else None
        if outing is None or participant is None:
            return
        rest_started = to_utc(datetime.fromisoformat(str(event["started_at"]).replace("Z", "+00:00")))
        last = self.cheers.last_opened_at(outing.outing_id, person_id)
        if not can_open(last, rest_started, outing.policy_int(ck.CHEER_OPEN_INTERVAL_MINUTES)):
            return
        for cheer in self.cheers.pending_for(outing.couple_id, person_id, for_update=True):
            if not child_allowed(participant.child_visibility, cheer.child_id):
                continue
            rest_id = str(event["rest_id"])
            points = self.accrual.accrue(outing.couple_id, outing.outing_id, PointReason.CHILD_CHEER, rest_id) or 0
            self.cheers.mark_opened(cheer.cheer_id, outing.outing_id, rest_id, now, points)
            for record in push_to(
                outing, [person_id], NotificationType.REST_CHEER_OPENED, now, data={"rest_id": rest_id}
            ):
                self.outbox.append(record)
            return


@dataclass
class CheerQueryService:
    """쉼에서 열린 응원 · 포인트 이력 조회."""

    outings: OutingRepositoryPort
    cheers: CheerRepositoryPort
    points: PointLedgerPort
    config: ConfigPort

    def rest_cheer(self, claims: ParentClaims, outing_id: str, rest_id: str) -> RestCheerResponse:
        """열린 응원이 있으면 내용, 없으면 안내."""
        outing = self.outings.get(outing_id)
        if outing is None or outing.couple_id != claims.couple_id or outing.participant(claims.person_id) is None:
            raise not_found()
        cheer = self.cheers.opened_for_rest(rest_id, claims.person_id)
        if cheer is None or cheer.opened_outing_id != outing_id:
            return RestCheerResponse(rest_id=rest_id, cheer=None, message="이번 쉼에는 열린 응원이 없어요")
        phrases = dict(self.config.get_snapshot([ck.CHEER_PRESET_PHRASES]).value(ck.CHEER_PRESET_PHRASES))
        return RestCheerResponse(
            rest_id=rest_id,
            cheer=CheerItem(sender_title=cheer.sender_title, message=cheer_text(cheer, phrases), points=cheer.points),
        )

    def history(self, claims: ParentClaims, page: int, size: int, outing_id: str | None = None) -> PointHistoryResponse:
        """부부 포인트 이력(쪽 번호 0부터). 나들이 번호를 받으면 그 나들이만 조회함."""
        rows = self.points.history(claims.couple_id, page * size, size + 1, outing_id=outing_id)
        items = [
            PointHistoryItem(earned_at=r.earned_at, reason=r.reason.value, points=r.points)  # type: ignore[arg-type]
            for r in rows[:size]
        ]
        return PointHistoryResponse(page=page, size=size, has_next=len(rows) > size, items=items)
