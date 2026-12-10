"""메시징 모델: 아웃박스 기록 · 사건 봉투 · 대기열 메시지 · 문자 결과 · 정리 결과."""
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class OutboxChannel(StrEnum):
    """아웃박스 경로: 서비스 간 사건 · 내부 측정 사건 · 문자 작업."""

    SERVICE_EVENT = "SERVICE_EVENT"
    INNER_EVENT = "INNER_EVENT"
    DELIVERY_JOB = "DELIVERY_JOB"


class OutboxStatus(StrEnum):
    """아웃박스 처리 상태."""

    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


@dataclass
class OutboxRecord:
    """아웃박스 한 건. sealed_fields에 적은 실림 칸은 저장소가 값 단위로 암호화함."""

    event_id: str
    event_type: str
    occurred_at: datetime
    channel: OutboxChannel
    payload: dict[str, Any] | None
    schema_version: int = 1
    status: OutboxStatus = OutboxStatus.PENDING
    attempt_count: int = 0
    sealed_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class QueueMessage:
    """구독 대기열에서 받은 메시지."""

    receipt: str
    body: str
    receive_count: int


@dataclass(frozen=True)
class SmsSendResult:
    """문자 발송 결과(성공 여부 · 실패 사유)."""

    success: bool
    failure_reason: str | None = None


@dataclass(frozen=True)
class RelayResult:
    """중계 한 번 실행 결과."""

    processed: int
    failed: int


@dataclass(frozen=True)
class CleanupResult:
    """미동의 정리 한 번 실행 결과."""

    noticed: int
    deleted: int
    purged: dict[str, int] = field(default_factory=dict)


def envelope(record: OutboxRecord) -> dict[str, Any]:
    """아웃박스 기록을 사건 봉투(EventEnvelope + 실림)로 바꿈."""
    body: dict[str, Any] = {
        "event_id": record.event_id,
        "event_type": record.event_type,
        "schema_version": record.schema_version,
        "occurred_at": record.occurred_at.isoformat(),
    }
    body.update(record.payload or {})
    return body
