"""나들이 서비스 포트(application이 바라는 바깥 기능 계약). 구현체는 bootstrap에서만 만듦."""

from abc import abstractmethod
from contextlib import AbstractContextManager
from datetime import date, datetime
from typing import Any, Protocol

from app.application.models.common import (
    AdminClaims,
    ChildLinkClaims,
    ConfigSnapshot,
    OutboxChannel,
    OutboxRecord,
    ParentClaims,
    RetentionPolicy,
)
from app.application.models.events import DepartureStatus, MemberNotificationProfile
from app.domain.cheerpoint.entities import Cheer, PointEntry
from app.domain.record.entities import OutingRecord, Photo, Review, SurveyAnswer
from app.domain.walk.entities import (
    AdminActionEntry,
    LocationAuditEntry,
    Outing,
    PauseWindow,
    PushMessage,
    Rest,
    RestAlert,
    RestSignal,
    ScheduleJob,
    StoredLocationPoint,
)
from app.domain.walk.enums import AlertStatus, ScheduleKind


class ClockPort(Protocol):
    """현재 시각."""

    @abstractmethod
    def now(self) -> datetime:
        """UTC 현재 시각(시간대 포함) 반환."""


class UnitOfWorkPort(Protocol):
    """트랜잭션 경계."""

    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]:
        """블록 안 저장소 호출을 한 트랜잭션으로 묶음. 예외면 되돌림. 중첩 호출은 바깥 트랜잭션에 합류."""


class OutboxPort(Protocol):
    """아웃박스 쓰기 · 가져가기."""

    @abstractmethod
    def append(self, record: OutboxRecord) -> None:
        """현재 트랜잭션에 아웃박스 한 줄 추가."""

    @abstractmethod
    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        """PENDING 줄을 잠가 가져옴(SKIP LOCKED, 트랜잭션 안에서 호출)."""

    @abstractmethod
    def mark_sent(self, event_id: str, sent_at: datetime) -> None:
        """보냄 표시."""

    @abstractmethod
    def mark_failed(self, event_id: str, error: str, final: bool) -> None:
        """실패 횟수 증가. final이면 FAILED로 닫음."""

    @abstractmethod
    def count(self, event_type: str, payload_filter: dict[str, str] | None = None) -> int:
        """사건 종류별 줄 수(시험 · 운영 확인용)."""


class NotificationFeedPort(Protocol):
    """화면 알림 조회(아웃박스 DELIVERY_JOB 읽기)."""

    @abstractmethod
    def list_for(
        self, outing_id: str, person_id: str, types: list[str], after: tuple[datetime, str] | None, limit: int
    ) -> list[dict[str, Any]]:
        """나들이 · 받는 사람 기준 알림을 오래된 순으로 limit개 반환(각 항목 occurred_at · event_id · payload)."""

    @abstractmethod
    def record_receipt(self, notification_id: str, person_id: str, received_at: datetime) -> bool:
        """받음 시각 기록. 그 사람 알림이 있으면 True."""


class ProcessedEventPort(Protocol):
    """처리한 사건 번호(멱등 소비)."""

    @abstractmethod
    def is_processed(self, event_id: str) -> bool:
        """이미 처리했는지 확인."""

    @abstractmethod
    def mark_processed(self, event_id: str, event_type: str, processed_at: datetime) -> None:
        """처리 완료 기록(현재 트랜잭션)."""


class EventPublisherPort(Protocol):
    """서비스 간 사건 발행(SNS 주제)."""

    @abstractmethod
    def publish(self, record: OutboxRecord) -> None:
        """사건 봉투를 event_type 메시지 속성과 함께 발행. 실패 시 DependencyUnavailableError."""


class ConfigPort(Protocol):
    """설정 표 읽기."""

    @abstractmethod
    def get_snapshot(self, keys: list[str] | None = None) -> ConfigSnapshot:
        """설정 스냅숏(판 번호 + 값). 못 읽으면 마지막 값, 한 번도 못 읽었으면 DependencyUnavailableError."""


class OutingRepositoryPort(Protocol):
    """나들이 · 참여자 · 쉼 · 신호 저장소."""

    @abstractmethod
    def get(self, outing_id: str, for_update: bool = False) -> Outing | None:
        """나들이와 참여자 조회."""

    @abstractmethod
    def find_open_by_couple(self, couple_id: str, for_update: bool = False) -> Outing | None:
        """부부의 진행 중(참여 대기 포함) 나들이."""

    @abstractmethod
    def find_by_start_request(self, start_request_id: str) -> Outing | None:
        """시작 요청 번호로 나들이 조회."""

    @abstractmethod
    def add(self, outing: Outing) -> None:
        """나들이 · 참여자 추가."""

    @abstractmethod
    def save(self, outing: Outing) -> None:
        """나들이 · 참여자 상태 저장."""

    @abstractmethod
    def list_invitations(self, person_id: str) -> list[Outing]:
        """그 사람이 INVITED인 진행 중 나들이."""

    @abstractmethod
    def list_participations(self, person_id: str, open_only: bool) -> list[Outing]:
        """그 사람이 참여한 나들이(진행 중만 또는 전체)."""

    @abstractmethod
    def people_of_couple(self, couple_id: str) -> list[str]:
        """그 부부 나들이에 참여한 사람 번호(중복 없음)."""

    @abstractmethod
    def list_inactive(self, cutoff: datetime, limit: int) -> list[tuple[str, str]]:
        """WALKING이면서 마지막 활동이 기준 이전인 (나들이, 사람) 목록."""

    @abstractmethod
    def list_unseen_notices(self, person_id: str) -> list[Outing]:
        """위치 보임이 켜졌던 닫힌 나들이 중 통보 미표시 건."""

    @abstractmethod
    def list_closed_since(self, since: datetime, limit: int) -> list[Outing]:
        """기준 뒤 닫힌 나들이."""

    @abstractmethod
    def pauses(self, outing_id: str, person_id: str) -> list[PauseWindow]:
        """멈춤 구간 목록."""

    @abstractmethod
    def open_pause(self, outing_id: str, person_id: str, paused_at: datetime) -> bool:
        """멈춤 구간 시작(이미 멈춤 중이면 False)."""

    @abstractmethod
    def close_pause(self, outing_id: str, person_id: str, resumed_at: datetime) -> bool:
        """멈춤 구간 끝(멈춤 중이 아니면 False)."""

    @abstractmethod
    def add_rest(self, rest: Rest) -> bool:
        """쉼 추가(같은 쉼 번호면 False)."""

    @abstractmethod
    def rests_of(self, outing_id: str, person_id: str) -> list[Rest]:
        """그 사람 쉼 목록."""

    @abstractmethod
    def find_signal(self, signal_id: str) -> RestSignal | None:
        """신호 번호로 조회."""

    @abstractmethod
    def last_signal(self, outing_id: str) -> RestSignal | None:
        """나들이의 마지막 신호."""

    @abstractmethod
    def add_signal(self, signal: RestSignal) -> None:
        """신호 추가."""


class AlertRepositoryPort(Protocol):
    """쉬어가자 알림 저장소."""

    @abstractmethod
    def get(self, alert_id: str, for_update: bool = False) -> RestAlert | None:
        """알림 조회."""

    @abstractmethod
    def add(self, alert: RestAlert) -> bool:
        """알림 추가(같은 번호면 False)."""

    @abstractmethod
    def update_status(self, alert_id: str, status: AlertStatus, at: datetime) -> None:
        """상태 변경(ACKNOWLEDGED면 확인 시각, RESENT면 재알림 시각)."""


class SchedulePort(Protocol):
    """DB 예약 표."""

    @abstractmethod
    def add(self, job: ScheduleJob) -> None:
        """예약 추가."""

    @abstractmethod
    def fetch_due(self, kind: ScheduleKind, now: datetime, limit: int) -> list[ScheduleJob]:
        """만기 PENDING 예약을 잠가 가져옴(SKIP LOCKED, 트랜잭션 안)."""

    @abstractmethod
    def mark_done(self, job_id: str) -> None:
        """처리됨."""

    @abstractmethod
    def cancel(
        self, outing_id: str, kind: ScheduleKind, person_id: str | None = None, ref_id: str | None = None
    ) -> int:
        """대기 예약 취소(조건 맞는 PENDING만), 취소 수 반환."""

    @abstractmethod
    def cancel_all(self, outing_id: str, kinds: list[ScheduleKind]) -> int:
        """나들이의 대기 예약 일괄 취소."""


class PushPort(Protocol):
    """푸시 전달(FCM 또는 화면 알림 피드)."""

    @abstractmethod
    def send(self, message: PushMessage) -> None:
        """기기 주소로 전달. 실패(주소 만료 · 제한 시간 · 차단기)는 DependencyUnavailableError."""


class LocationQueuePort(Protocol):
    """위치 대기열."""

    @abstractmethod
    def enqueue(self, body: dict[str, Any]) -> str:
        """메시지 넣기, 메시지 번호 반환. 실패 시 DependencyUnavailableError."""

    @abstractmethod
    def receive(self, max_messages: int, wait_seconds: int) -> list[tuple[str, dict[str, Any]]]:
        """(수신 표, 본문) 목록."""

    @abstractmethod
    def delete(self, receipt_handle: str) -> None:
        """처리한 메시지 삭제."""

    @abstractmethod
    def ping(self) -> bool:
        """연결 확인."""


class SubscriptionQueuePort(Protocol):
    """구독 대기열(E-2 수신)."""

    @abstractmethod
    def receive(self, max_messages: int, wait_seconds: int) -> list[tuple[str, dict[str, Any]]]:
        """(수신 표, 본문) 목록."""

    @abstractmethod
    def delete(self, receipt_handle: str) -> None:
        """처리한 메시지 삭제."""

    @abstractmethod
    def ping(self) -> bool:
        """연결 확인."""


class LocationStorePort(Protocol):
    """위치 저장 칸(전용 계정 · 좌표 암호)."""

    @abstractmethod
    def save_points(self, points: list[StoredLocationPoint], expires_on: date) -> int:
        """멱등 저장((사람, 순번, 시각) 고유), 새로 들어간 수 반환."""

    @abstractmethod
    def latest_point(self, outing_id: str, person_id: str) -> StoredLocationPoint | None:
        """판정 제외 아닌 마지막 점."""

    @abstractmethod
    def route(self, outing_id: str, person_id: str) -> list[StoredLocationPoint]:
        """그 사람 경로(순번 순)."""

    @abstractmethod
    def extend_expiry(self, outing_id: str, person_id: str, expires_on: date) -> int:
        """만료일을 늦추기만 함(GREATEST)."""

    @abstractmethod
    def set_expiry(self, outing_id: str, person_id: str, expires_on: date) -> int:
        """만료일을 그대로 바꿈(추억 지도 끄기)."""

    @abstractmethod
    def delete_by_person(self, person_id: str, batch_size: int) -> int:
        """그 사람 점 묶음 반복 삭제, 지운 수 반환."""

    @abstractmethod
    def expired_groups(self, before: date, limit: int) -> list[tuple[str, str, int]]:
        """만료일이 기준 이전인 (사람, 나들이, 점 수) 묶음."""

    @abstractmethod
    def delete_expired(self, person_id: str, outing_id: str, before: date, batch_size: int) -> int:
        """그 묶음의 만료 점 삭제."""

    @abstractmethod
    def ensure_partitions(self, months_ahead: int, today: date) -> list[str]:
        """앞 달 파티션 미리 만들기, 만든 이름 반환."""

    @abstractmethod
    def ping(self) -> bool:
        """연결 확인."""


class LocationCipherPort(Protocol):
    """좌표 칸 암호."""

    @abstractmethod
    def encrypt(self, lat: float, lng: float) -> bytes:
        """좌표를 암호문(키 판 머리 포함)으로."""

    @abstractmethod
    def decrypt(self, cipher: bytes) -> tuple[float, float]:
        """암호문을 좌표로."""


class LocationAuditPort(Protocol):
    """위치정보 확인자료(덧붙이기 전용)."""

    @abstractmethod
    def append(self, entry: LocationAuditEntry) -> None:
        """현재 트랜잭션에 한 줄 추가."""


class AdminActionLogPort(Protocol):
    """운영자 조작 기록(덧붙이기 전용)."""

    @abstractmethod
    def append(self, entry: AdminActionEntry) -> None:
        """현재 트랜잭션에 한 줄 추가."""


class CourseClientPort(Protocol):
    """S-2 코스 출발 가능 여부."""

    @abstractmethod
    def check_departure(self, course_id: str, bundle_version: int) -> DepartureStatus:
        """제한 1초 · 차단기. 실패 · 차단기 열림은 DependencyUnavailableError."""


class MemberClientPort(Protocol):
    """S-3 회원 알림 대상."""

    @abstractmethod
    def get_notification_profile(self, couple_id: str) -> MemberNotificationProfile:
        """제한 1초 · 차단기. 실패 · 차단기 열림은 DependencyUnavailableError."""


class ChildLinkKeyStatusPort(Protocol):
    """자녀 링크 열쇠의 폐기 · 만료 상태 확인(회원 서비스가 상태 원본)."""

    @abstractmethod
    def is_active(self, key_id: str, child_id: str) -> bool:
        """열쇠가 살아 있으면 True, 폐기 · 만료 · 없음이면 False. 확인 실패는 DependencyUnavailableError(닫힘)."""


class RecordRepositoryPort(Protocol):
    """나들이 기록 · 후기 · 사진 · 질문 답 · 좋아요 저장소."""

    @abstractmethod
    def get(self, outing_id: str) -> OutingRecord | None:
        """기록 조회."""

    @abstractmethod
    def add(self, record: OutingRecord) -> bool:
        """기록 추가(이미 있으면 False)."""

    @abstractmethod
    def list_by_couple(self, couple_id: str, limit: int) -> list[OutingRecord]:
        """최근 기록부터."""

    @abstractmethod
    def find_review(self, outing_id: str, writer_id: str) -> Review | None:
        """내 후기."""

    @abstractmethod
    def upsert_review(self, review: Review) -> None:
        """후기 추가 또는 고침."""

    @abstractmethod
    def reviews(self, outing_id: str) -> list[Review]:
        """나들이 후기."""

    @abstractmethod
    def photos(self, outing_id: str) -> list[Photo]:
        """나들이 사진 키."""

    @abstractmethod
    def add_photo(self, photo: Photo) -> bool:
        """사진 키 추가(이미 있으면 False)."""

    @abstractmethod
    def find_survey(self, outing_id: str, person_id: str) -> SurveyAnswer | None:
        """질문 답."""

    @abstractmethod
    def add_survey(self, answer: SurveyAnswer) -> bool:
        """첫 답만 저장(이미 있으면 False)."""

    @abstractmethod
    def add_like(self, person_id: str, course_id: str, outing_id: str, liked_at: datetime) -> bool:
        """좋아요 추가((사람, 코스) 이미 있으면 False)."""


class PhotoStoragePort(Protocol):
    """사진 저장소(미리 서명 주소)."""

    @abstractmethod
    def upload_url(self, photo_key: str, content_type: str, size_bytes: int, ttl_seconds: int) -> str:
        """올리기 주소."""

    @abstractmethod
    def view_url(self, photo_key: str, ttl_seconds: int) -> str:
        """보기 주소. 저장소 불가는 DependencyUnavailableError."""

    @abstractmethod
    def exists(self, photo_key: str) -> int | None:
        """파일이 있으면 크기, 없으면 None. 저장소 불가는 DependencyUnavailableError."""


class CheerRepositoryPort(Protocol):
    """자녀 응원 저장소."""

    @abstractmethod
    def find_by_request(self, request_id: str) -> Cheer | None:
        """요청 번호로 조회."""

    @abstractmethod
    def count_pending(self, couple_id: str, recipient_parent_id: str) -> int:
        """받을 부모님 앞 대기 응원 수."""

    @abstractmethod
    def add(self, cheer: Cheer) -> None:
        """응원 추가."""

    @abstractmethod
    def pending_for(self, couple_id: str, recipient_parent_id: str, for_update: bool) -> list[Cheer]:
        """대기 응원(오래된 순)."""

    @abstractmethod
    def last_opened_at(self, outing_id: str, recipient_parent_id: str) -> datetime | None:
        """그 나들이에서 마지막 열린 시각."""

    @abstractmethod
    def mark_opened(self, cheer_id: str, outing_id: str, rest_id: str, opened_at: datetime, points: int) -> None:
        """열림 표시."""

    @abstractmethod
    def opened_for_rest(self, rest_id: str, recipient_parent_id: str) -> Cheer | None:
        """쉼에서 열린 응원."""

    @abstractmethod
    def opened_in_outing(self, outing_id: str) -> list[Cheer]:
        """나들이에서 열린 응원."""


class PointLedgerPort(Protocol):
    """포인트 통장 · 요약 표."""

    @abstractmethod
    def lock_summary(self, couple_id: str, now: datetime) -> int:
        """요약 표 행을 만들거나 잠그고 누적 합계 반환."""

    @abstractmethod
    def earned_in_outing(self, outing_id: str) -> int:
        """나들이에서 적립한 합계."""

    @abstractmethod
    def add_entry(self, entry: PointEntry) -> bool:
        """원장 추가(고유 키 중복이면 False) + 요약 표 합계 갱신."""

    @abstractmethod
    def total(self, couple_id: str) -> int:
        """누적 포인트."""

    @abstractmethod
    def history(self, couple_id: str, offset: int, limit: int, *, outing_id: str | None = None) -> list[PointEntry]:
        """부부의 최근 이력. 나들이 번호를 받으면 그 나들이만 조회함."""


class RetentionPort(Protocol):
    """표준 보관 기간 정리(아웃박스 · 처리한 사건 · 끝난 예약)."""

    @abstractmethod
    def purge_expired(self, now: datetime, policy: RetentionPolicy) -> dict[str, int]:
        """기간 지난 줄 삭제, 표별 지운 수 반환."""


class HealthProbePort(Protocol):
    """DB 연결 확인."""

    @abstractmethod
    def ping(self) -> bool:
        """SELECT 1 성공 여부."""


class TokenVerifierPort(Protocol):
    """사람 토큰 검증(부모님 접근 토큰 · 자녀 링크 열쇠 · 운영자 토큰)."""

    @abstractmethod
    def verify_parent(self, token: str) -> ParentClaims:
        """부모님 접근 토큰 클레임. 서명 · 기한 · 발급자가 틀리면 OutingError(UNAUTHORIZED, 401)."""

    @abstractmethod
    def verify_child_link(self, token: str) -> ChildLinkClaims:
        """자녀 링크 열쇠 클레임. 틀리면 OutingError(UNAUTHORIZED, 401)."""

    @abstractmethod
    def verify_admin(self, token: str) -> AdminClaims:
        """운영자 토큰 클레임(역할 포함). 틀리면 OutingError(UNAUTHORIZED, 401)."""
