"""포트 사이에 오가는 내부 기록(DTO). 외부 기술 타입을 싣지 않음."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.domain.entities import GeoPoint
from app.domain.enums import ControlSourceType, OutboxChannel, ShelterCheckStatus, ShelterType


@dataclass(frozen=True)
class ParentClaims:
    """부모님 토큰 클레임(sub = 사람 번호)."""

    person_id: str
    couple_id: str
    device_id: str | None


@dataclass(frozen=True)
class OperatorClaims:
    """운영자 토큰 클레임(sub = 운영자 번호, 역할 목록)."""

    operator_id: str
    roles: frozenset[str]


@dataclass(frozen=True)
class ServiceClaims:
    """서비스 토큰 클레임(sub = 부르는 서비스 이름)."""

    subject: str


@dataclass(frozen=True)
class OutboxRecord:
    """아웃박스 한 줄(업무 저장과 같은 트랜잭션으로 적음)."""

    event_id: str
    event_type: str
    schema_version: int
    occurred_at: datetime
    channel: OutboxChannel
    payload: dict[str, Any] | None
    attempt_count: int = 0


@dataclass(frozen=True)
class ParsedGpx:
    """경로 파일 해석 결과."""

    points: list[GeoPoint]
    distance_km: float
    uphill_m: float | None  # 고도 기록이 있으면 오르막 합(m), 없으면 None


@dataclass(frozen=True)
class PhotoUploadTicket:
    """사진 올리기 열쇠(서명된 주소)."""

    photo_key: str
    upload_url: str
    expires_at: datetime


@dataclass(frozen=True)
class SourceFetch:
    """바깥 통제 출처 한 번 조회 결과."""

    source_type: ControlSourceType
    agency_name: str
    kogl_type: int
    dataset_name: str | None
    controlled_refs: list[str]
    fetched_at: datetime


@dataclass(frozen=True)
class SourceFetchState:
    """출처별 마지막 성공값(source_fetch_result 한 줄)."""

    source_type: ControlSourceType
    agency_name: str
    controlled_refs: list[str]
    fetched_at: datetime


@dataclass(frozen=True)
class PublicTrailRecord:
    """공공 등산로 정보 한 줄(산림청 등산로정보)."""

    trail_ref: str
    trail_name: str
    region_code: str
    kogl_type: int
    agency_name: str
    dataset_name: str | None


@dataclass(frozen=True)
class ShelterLocator:
    """쉼터가 어느 코스에 속하는지 찾은 결과."""

    shelter_id: str
    course_id: str
    course_name: str
    shelter_name: str
    shelter_type: ShelterType
    last_checked_date: date | None
    check_status: ShelterCheckStatus


@dataclass(frozen=True)
class DailyCheckResult:
    """일일 쉼터 점검 결과."""

    run_id: str
    checked_on: date
    recent_check_ratio: float
    overdue_shelter_ids: list[str]


@dataclass(frozen=True)
class OperationEntry:
    """운영자 조작 기록 한 줄."""

    operator_id: str
    action: str
    target_id: str
    detail: dict[str, Any]
    occurred_at: datetime


@dataclass(frozen=True)
class RetentionPolicy:
    """표준 보관 기간(일). 설정 표 retention_days에서 읽음."""

    report_group_days: int
    daily_check_days: int
    manual_check_days: int
    operation_log_days: int
    outbox_sent_days: int
    processed_event_days: int


@dataclass(frozen=True)
class CleanupResult:
    """보관 기간 정리 결과(표 → 지운 행 수)."""

    deleted: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class StoredBundle:
    """저장소에 올린 묶음 파일 정보."""

    path: str
    sha256: str
    size_bytes: int
