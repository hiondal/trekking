"""서비스 공통 도우미: 번호 만들기, 아웃박스 줄 만들기."""

import uuid
from datetime import datetime
from typing import Any

from app.application.models.common import OutboxChannel, OutboxRecord
from app.application.models.events import PUSH_REQUESTED
from app.domain.walk.entities import Outing, PushMessage
from app.domain.walk.enums import NotificationType
from app.domain.walk.messages import render


def new_id() -> str:
    """UUID 문자열."""
    return str(uuid.uuid4())


def service_event(event_type: str, payload: dict[str, Any], now: datetime) -> OutboxRecord:
    """서비스 간 사건(SNS 발행 대상) 줄."""
    return OutboxRecord(new_id(), event_type, OutboxChannel.SERVICE_EVENT, now, payload)


def inner_event(event_type: str, payload: dict[str, Any], now: datetime) -> OutboxRecord:
    """서비스 안 사건(안쪽 사건 소비자 대상) 줄."""
    return OutboxRecord(new_id(), event_type, OutboxChannel.INNER_EVENT, now, payload)


def push_job(message: PushMessage, now: datetime, event_type: str = PUSH_REQUESTED) -> OutboxRecord:
    """푸시 전달 작업(DELIVERY_JOB) 줄. 실림의 notification_id는 생성 칸으로 색인됨."""
    payload: dict[str, Any] = {
        "notification_id": message.notification_id,
        "outing_id": message.outing_id,
        "recipient_person_id": message.recipient_person_id,
        "notification_type": message.notification_type.value,
        "message": message.message,
        "device_tokens": list(message.device_tokens),
        "silent": message.silent,
        "data": message.data,
    }
    return OutboxRecord(new_id(), event_type, OutboxChannel.DELIVERY_JOB, now, payload)


def push_to(
    outing: Outing,
    person_ids: list[str],
    kind: NotificationType,
    now: datetime,
    *,
    message: str | None = None,
    silent: bool = False,
    data: dict[str, Any] | None = None,
) -> list[OutboxRecord]:
    """받는 사람마다 푸시 작업 한 줄씩(같은 문구)."""
    records: list[OutboxRecord] = []
    for person_id in person_ids:
        participant = outing.participant(person_id)
        tokens = tuple(participant.device_tokens) if participant else ()
        push = PushMessage(
            notification_id=new_id(),
            outing_id=outing.outing_id,
            recipient_person_id=person_id,
            notification_type=kind,
            message=message or render(kind),
            device_tokens=tokens,
            silent=silent,
            data=dict(data or {}),
        )
        records.append(push_job(push, now))
    return records


def iso(moment: datetime) -> str:
    """사건 실림용 UTC ISO 문자열."""
    return moment.isoformat().replace("+00:00", "Z")
