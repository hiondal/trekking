"""화면 알림 조회 · 받음 기록 · 푸시 전달 유스케이스(G-2, UFR-WALK-050a · 060 · 160 · 170)."""

import base64
import logging
from dataclasses import dataclass
from datetime import datetime

from app.application.models.common import (
    DependencyUnavailableError,
    OutboxChannel,
    OutboxRecord,
    ParentClaims,
    RecordedResponse,
    invalid,
    not_found,
)
from app.application.models.events import PUSH_FALLBACK
from app.application.models.walk import OutingNotification, OutingNotificationListResponse
from app.application.ports import (
    ClockPort,
    ConfigPort,
    NotificationFeedPort,
    OutboxPort,
    OutingRepositoryPort,
    PushPort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import new_id, push_job
from app.domain.walk.entities import PushMessage
from app.domain.walk.enums import FEED_NOTIFICATION_TYPES, NotificationType
from app.domain.walk.messages import render

logger = logging.getLogger(__name__)


def encode_cursor(occurred_at: datetime, event_id: str) -> str:
    """다음 쪽 표지(시각 · 사건 번호)."""
    raw = f"{occurred_at.isoformat()}|{event_id}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    """다음 쪽 표지 풀기. 형식이 틀리면 400."""
    try:
        text = base64.urlsafe_b64decode(cursor.encode()).decode()
        moment, event_id = text.split("|", 1)
        return datetime.fromisoformat(moment), event_id
    except (ValueError, UnicodeDecodeError) as exc:
        raise invalid("after", "invalid cursor") from exc


@dataclass
class NotificationFeedService:
    """화면 알림 조회(아웃박스 DELIVERY_JOB) · 휴대폰 받음 신호."""

    outings: OutingRepositoryPort
    feed: NotificationFeedPort
    config: ConfigPort

    def list(
        self, claims: ParentClaims, outing_id: str, after: str | None, limit: int
    ) -> OutingNotificationListResponse:
        """내게 온 알림을 오래된 순으로, 다음 쪽 표지와 조회 간격을 함께 반환."""
        outing = self.outings.get(outing_id)
        if outing is None or outing.couple_id != claims.couple_id or outing.participant(claims.person_id) is None:
            raise not_found()
        cursor = decode_cursor(after) if after else None
        types = [t.value for t in FEED_NOTIFICATION_TYPES]
        rows = self.feed.list_for(outing_id, claims.person_id, types, cursor, limit + 1)
        has_more = len(rows) > limit
        rows = rows[:limit]
        items = [
            OutingNotification(
                notification_id=str(row["payload"]["notification_id"]),
                notification_type=str(row["payload"]["notification_type"]),
                occurred_at=row["occurred_at"],
                message=str(row["payload"].get("message", "")),
                data=dict(row["payload"].get("data") or {}),
            )
            for row in rows
        ]
        next_cursor = encode_cursor(rows[-1]["occurred_at"], str(rows[-1]["event_id"])) if rows else after
        poll = self.config.get_snapshot([ck.NOTIFICATION_POLL_INTERVAL_SECONDS]).int_value(
            ck.NOTIFICATION_POLL_INTERVAL_SECONDS
        )
        return OutingNotificationListResponse(
            items=items, next_cursor=next_cursor if (rows or has_more) else after, poll_interval_seconds=poll
        )

    def receipt(self, claims: ParentClaims, notification_id: str, received_at: datetime) -> RecordedResponse:
        """알림 행에 받은 시각 기록."""
        return RecordedResponse(recorded=self.feed.record_receipt(notification_id, claims.person_id, received_at))


@dataclass
class PushDispatchService:
    """DELIVERY_JOB 전달: 성공이면 SENT, 실패면 FAILED + 상대 휴대폰 대체 알림(한 트랜잭션)."""

    uow: UnitOfWorkPort
    outbox: OutboxPort
    outings: OutingRepositoryPort
    push: PushPort
    clock: ClockPort

    def run_once(self, limit: int) -> int:
        """보내지 않은 푸시 작업을 잠가 가져와 하나씩 전달, 처리 수 반환."""
        with self.uow.transaction():
            jobs = self.outbox.fetch_pending(OutboxChannel.DELIVERY_JOB, limit)
            for job in jobs:
                self._dispatch(job)
        return len(jobs)

    def _dispatch(self, job: OutboxRecord) -> None:
        """한 작업 전달."""
        now = self.clock.now()
        payload = job.payload
        message = PushMessage(
            notification_id=str(payload["notification_id"]),
            outing_id=str(payload["outing_id"]),
            recipient_person_id=str(payload["recipient_person_id"]),
            notification_type=NotificationType(str(payload["notification_type"])),
            message=str(payload.get("message", "")),
            device_tokens=tuple(payload.get("device_tokens") or ()),
            silent=bool(payload.get("silent", False)),
            data=dict(payload.get("data") or {}),
        )
        try:
            self.push.send(message)
        except DependencyUnavailableError as exc:
            self.outbox.mark_failed(job.event_id, str(exc)[:500], final=True)
            if job.event_type != PUSH_FALLBACK and not message.silent:
                self._fallback(message, now)
            logger.warning("push failed notification_id=%s reason=%s", message.notification_id, exc)
            return
        self.outbox.mark_sent(job.event_id, now)

    def _fallback(self, failed: PushMessage, now: datetime) -> None:
        """실패한 휴대폰 대신 켜진 상대 휴대폰에 '상대 휴대폰을 확인할 수 없어요' 전달."""
        outing = self.outings.get(failed.outing_id)
        if outing is None:
            return
        partner = outing.partner_of(failed.recipient_person_id)
        if partner is None:
            return
        fallback = PushMessage(
            notification_id=new_id(),
            outing_id=outing.outing_id,
            recipient_person_id=partner.person_id,
            notification_type=NotificationType.PARTNER_DEVICE_UNREACHABLE,
            message=render(NotificationType.PARTNER_DEVICE_UNREACHABLE),
            device_tokens=tuple(partner.device_tokens),
            data={
                "message_key": NotificationType.PARTNER_DEVICE_UNREACHABLE.value,
                "original_notification_id": failed.notification_id,
                "original_type": failed.notification_type.value,
            },
        )
        self.outbox.append(push_job(fallback, now, PUSH_FALLBACK))
