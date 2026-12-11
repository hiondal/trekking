"""코스 서비스 포트(인터페이스). application이 소유하고 바깥 어댑터가 명시적으로 상속해 구현함.

모든 저장소 포트는 UnitOfWorkPort.transaction() 안에서만 부름(같은 트랜잭션 · 같은 연결).
"""

from __future__ import annotations

from abc import abstractmethod
from contextlib import AbstractContextManager
from datetime import date, datetime
from typing import Any, Protocol

from app.application.models.records import (
    CleanupResult,
    DailyCheckResult,
    OperationEntry,
    OutboxRecord,
    ParsedGpx,
    PhotoUploadTicket,
    PublicTrailRecord,
    RetentionPolicy,
    ServiceClaims,
    ShelterLocator,
    SourceFetch,
    SourceFetchState,
    StoredBundle,
)
from app.domain.entities import (
    ControlSource,
    Course,
    LicenseInfo,
    ReasonSentence,
    RecommendationView,
    ReportGroup,
    SavedCourse,
    SentenceKey,
    WalkingCondition,
    WeatherReading,
    WeatherSnapshot,
)
from app.domain.enums import (
    ControlSourceType,
    ControlStatus,
    OutboxChannel,
    ReportType,
    ShelterAvailability,
    ShelterCheckStatus,
)


class UnitOfWorkPort(Protocol):
    """업무 저장 · 아웃박스 적재를 한 트랜잭션으로 묶는 계약."""

    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]:
        """트랜잭션을 열고, 블록이 정상 종료되면 커밋 · 예외면 롤백함.

        부수효과: 블록 안 저장소 포트 호출이 모두 같은 DB 연결을 씀. 중첩 호출은 바깥 트랜잭션에 합류함.
        """


class ClockPort(Protocol):
    """주입 시계(시험에서 시각 고정)."""

    @abstractmethod
    def now(self) -> datetime:
        """현재 UTC 시각(시간대 정보 포함)을 돌려줌. 부수효과 없음."""


class ConfigPort(Protocol):
    """설정 표(External Configuration Store) 읽기 계약."""

    @abstractmethod
    def get_snapshot(self) -> dict[str, Any]:
        """설정 키 → 값(JSON 해석 결과) 전체를 돌려줌.

        반환값: 프로세스 안 캐시(CONFIG_CACHE_TTL_SECONDS) 기한 안이면 캐시 값임.
        예외: 설정 표를 읽지 못하면 DependencyUnavailableError를 발생시킴.
        """

    @abstractmethod
    def get_fresh_snapshot(self) -> dict[str, Any]:
        """캐시를 건너뛰고 설정 표를 바로 읽어 돌려주고, 캐시도 그 값으로 바꿈.

        용도: 설정 묶음 발행처럼 방금 바뀐 값이 꼭 반영돼야 하는 곳(ConfigChanged 처리).
        예외: 설정 표를 읽지 못하면 DependencyUnavailableError를 발생시킴.
        """


class MemberClientPort(Protocol):
    """회원 서비스 S-1 걷기 조건 조회 계약."""

    @abstractmethod
    def get_walking_condition(self, couple_id: str, timeout_seconds: float) -> WalkingCondition:
        """부부 걷기 조건(가명 번호 · 약한 쪽 체력 단계 · 추천 지역 · 프로필 판)을 읽음.

        인자: timeout_seconds는 설정값(1초). 재시도하지 않음.
        예외: 제한 시간 초과 · 차단기 열림 · 4xx/5xx 응답이면 DependencyUnavailableError를 발생시킴.
        부수효과: 없음(회원 DB 읽기만).
        """


class TokenVerifierPort(Protocol):
    """토큰 서명 · 기한 · 대상 검증 계약(AUTH_MODE=local_jwt)."""

    @abstractmethod
    def verify_human(self, token: str) -> dict[str, Any]:
        """사람(부모님 · 운영자) 토큰을 검증하고 클레임 dict를 돌려줌.

        예외: 서명 · 기한 · 발급자 · 대상이 틀리면 CourseError(UNAUTHORIZED, 401)를 발생시킴.
        """

    @abstractmethod
    def verify_service(self, token: str) -> ServiceClaims:
        """서비스 토큰(aud = 코스)을 검증함.

        예외: 서비스 토큰이 아니면 CourseError(UNAUTHORIZED 401 또는 사람 토큰이면 FORBIDDEN 403)를 발생시킴.
        """


class CourseRepositoryPort(Protocol):
    """코스 모델(코스 · 구간 · 쉼터 · 출처 · 이용 조건) 저장소 계약."""

    @abstractmethod
    def get(self, course_id: str) -> Course | None:
        """코스 한 개를 전체 모양으로 읽음. 없으면 None."""

    @abstractmethod
    def list_by_region(self, region_code: str) -> list[Course]:
        """지역의 등록된 코스를 전체 모양으로 읽음. 없으면 빈 목록."""

    @abstractmethod
    def list_all(self) -> list[Course]:
        """등록된 코스 전체를 읽음(정기 작업 · 운영자 화면용)."""

    @abstractmethod
    def get_many(self, course_ids: list[str]) -> dict[str, Course]:
        """여러 코스를 번호 → 코스로 읽음. 없는 번호는 빠짐."""

    @abstractmethod
    def name_exists(self, course_name: str) -> bool:
        """같은 이름 코스가 이미 있는지 확인함(구별 이름 요구 판단)."""

    @abstractmethod
    def add(self, course: Course) -> None:
        """새 코스와 하위 행을 저장함. 예외: 이름 · 구별 이름 중복이면 CourseError(409)를 발생시킴."""

    @abstractmethod
    def update_control_source(self, course_id: str, source: ControlSource) -> None:
        """출처 한 줄의 통제 여부 · 마지막 성공 시각을 바꿈."""

    @abstractmethod
    def update_control_status(
        self, course_id: str, status: ControlStatus, checked_at: datetime, changed_at: datetime | None
    ) -> None:
        """코스 통제 상태 · 판정 시각을 저장함. changed_at이 None이면 바뀐 시각은 그대로 둠."""

    @abstractmethod
    def add_manual_check(
        self,
        course_id: str,
        source_type: ControlSourceType,
        is_controlled: bool,
        checked_at: datetime,
        notice_url: str,
        operator_id: str,
    ) -> None:
        """운영자 수기 확인 기록을 덧붙임."""

    @abstractmethod
    def increment_like(self, course_id: str) -> bool:
        """좋아요 수를 1 늘림. 반환값: 코스가 없으면 False."""

    @abstractmethod
    def set_bundle_version(self, course_id: str, version: int) -> None:
        """현재 코스 묶음 판 번호를 저장함."""

    @abstractmethod
    def find_shelter(self, shelter_id: str) -> ShelterLocator | None:
        """쉼터 번호로 쉼터와 소속 코스를 찾음. 없으면 None."""

    @abstractmethod
    def list_shelters(self) -> list[ShelterLocator]:
        """모든 쉼터 요약(재확인 목록 · 일일 점검용)."""

    @abstractmethod
    def update_shelter_check(
        self,
        shelter_id: str,
        checked_date: date,
        availability: ShelterAvailability,
        photo_keys: list[str],
        checked_by: str,
    ) -> None:
        """쉼터 재확인 결과(RECHECKED · 확인 날짜 · 이용 상태 · 사진)를 저장함."""

    @abstractmethod
    def set_shelter_check_status(self, shelter_ids: list[str], status: ShelterCheckStatus) -> int:
        """쉼터 확인 상태를 한꺼번에 바꿈. 반환값: 바뀐 행 수."""


class SourceFetchRepositoryPort(Protocol):
    """통제 출처 마지막 성공값 · 공공 코스 정보 저장소 계약."""

    @abstractmethod
    def list_states(self) -> list[SourceFetchState]:
        """출처별 마지막 성공값 목록."""

    @abstractmethod
    def save(self, fetch: SourceFetch) -> None:
        """출처 마지막 성공값을 덮어씀(출처당 1행)."""

    @abstractmethod
    def upsert_public_trails(self, records: list[PublicTrailRecord]) -> int:
        """공공 코스 정보를 넣거나 갱신함. 반환값: 처리 행 수."""

    @abstractmethod
    def list_region_licenses(self, region_code: str) -> list[LicenseInfo]:
        """지역 공공 코스 정보의 출처 · 이용 조건(중복 없이). 코스 등록 때 코스 출처 표시로 합침."""


class WeatherCachePort(Protocol):
    """지역 날씨 격자 · 저장값(Cache-Aside 저장소) 계약."""

    @abstractmethod
    def list_regions(self) -> list[tuple[str, int, int]]:
        """(지역 코드, 격자 X, 격자 Y) 목록."""

    @abstractmethod
    def get_grid(self, region_code: str) -> tuple[int, int] | None:
        """지역 격자 좌표. 없는 지역이면 None."""

    @abstractmethod
    def get_candidate_version(self, region_code: str) -> int:
        """지역 후보 판 번호. 없는 지역이면 0."""

    @abstractmethod
    def bump_candidate_version(self, region_code: str) -> int:
        """지역 후보 판 번호를 행 잠금 뒤 1 올리고 새 값을 돌려줌."""

    @abstractmethod
    def get_snapshot(self, region_code: str) -> WeatherSnapshot | None:
        """지역 날씨 저장값. 없으면 None."""

    @abstractmethod
    def save_snapshot(self, snapshot: WeatherSnapshot) -> None:
        """지역 날씨 저장값을 덮어씀."""


class WeatherApiPort(Protocol):
    """기상청 단기예보 · 특보 조회 계약."""

    @abstractmethod
    def fetch(self, region_code: str, grid_x: int, grid_y: int, timeout_seconds: float) -> WeatherReading:
        """격자 예보 · 지역 특보를 읽어 수치로 바꿈(ACL).

        예외: 시간 초과 · 인증 오류(오류 코드는 메시지에, 키 값은 가림) · 차단기 열림이면
        DependencyUnavailableError를 발생시킴. 부수효과: 없음.
        """


class ControlFeedPort(Protocol):
    """자동 통제 정보 출처(산불 입산통제 · 국립공원 탐방로) 조회 계약."""

    @abstractmethod
    def source_type(self) -> ControlSourceType:
        """이 출처의 종류."""

    @abstractmethod
    def is_enabled(self) -> bool:
        """자동 읽기가 켜져 있는지(국립공원은 기본 꺼짐)."""

    @abstractmethod
    def fetch(self, source_refs: list[str], timeout_seconds: float) -> SourceFetch:
        """통제 중인 구역 · 탐방로 코드 목록을 읽음.

        인자: source_refs는 우리 코스가 가진 출처 쪽 코드 목록(대조 대상).
        예외: 실패하면 DependencyUnavailableError(호출 쪽은 마지막 성공값 유지).
        """


class TrailCatalogPort(Protocol):
    """공공 코스 정보(산림청 등산로정보 · 두루누비) 조회 계약."""

    @abstractmethod
    def fetch(self, region_code: str, query: str, timeout_seconds: float) -> list[PublicTrailRecord]:
        """검색어(산 이름 · 코스 이름)로 공공 코스 정보를 읽음.

        예외: 실패하면 DependencyUnavailableError. 부수효과: 없음.
        """


class RecommendationViewPort(Protocol):
    """AI 추천 결과 사본 · 이유 문장 사본 저장소 계약."""

    @abstractmethod
    def get_view(self, pseudonym_id: str, region_code: str) -> RecommendationView | None:
        """가명 번호 · 지역의 추천 사본. 없으면 None."""

    @abstractmethod
    def upsert_view_if_newer(self, view: RecommendationView) -> bool:
        """computed_at이 더 늦을 때만 사본을 교체함. 반환값: 교체했으면 True."""

    @abstractmethod
    def delete_views(self, pseudonym_id: str, computed_before: datetime | None = None) -> int:
        """가명 번호의 추천 사본을 지움. computed_before가 있으면 그 시각 이전 계산분만. 반환값: 지운 수."""

    @abstractmethod
    def get_sentences(self, keys: list[SentenceKey]) -> dict[SentenceKey, ReasonSentence]:
        """조합 키별 이유 문장 사본. 없는 키는 빠짐."""

    @abstractmethod
    def upsert_sentence_if_newer(self, sentence: ReasonSentence) -> bool:
        """generated_at이 더 늦을 때만 문장을 덮어씀. 반환값: 바꿨으면 True."""


class SavedCourseRepositoryPort(Protocol):
    """담은 코스 저장소 계약."""

    @abstractmethod
    def upsert(self, saved: SavedCourse) -> None:
        """(부부, 코스) 한 건으로 넣거나 날짜 · 담은 시각을 바꿈."""

    @abstractmethod
    def list_by_couple(self, couple_id: str) -> list[SavedCourse]:
        """부부가 담은 코스 목록(정렬은 호출 쪽)."""

    @abstractmethod
    def delete_by_couple(self, couple_id: str) -> int:
        """부부가 담은 코스를 모두 지움. 반환값: 지운 수."""


class InterestRepositoryPort(Protocol):
    """이용권 기능 관심 저장소 계약."""

    @abstractmethod
    def add_if_absent(self, couple_id: str, feature_code: str, recorded_at: datetime) -> bool:
        """(부부, 기능) 한 번만 기록함. 반환값: 새로 기록했으면 True."""

    @abstractmethod
    def delete_by_couple(self, couple_id: str) -> int:
        """부부의 관심 기록을 모두 지움. 반환값: 지운 수."""


class ShelterReportRepositoryPort(Protocol):
    """쉼터 제보 묶음 · 일일 점검 결과 저장소 계약."""

    @abstractmethod
    def add_or_increment(self, group_id: str, shelter_id: str, report_type: ReportType, at: datetime) -> None:
        """처리 전 같은 쉼터 · 같은 종류 묶음이 있으면 횟수 +1, 없으면 group_id로 새 묶음을 만듦."""

    @abstractmethod
    def list_pending(self) -> list[ReportGroup]:
        """처리 전 제보 묶음 전체."""

    @abstractmethod
    def existing_group_ids(self, shelter_id: str, group_ids: list[str]) -> set[str]:
        """주어진 번호 중 이 쉼터의 제보 묶음(처리 전 · 후 모두)으로 실제 있는 번호만 돌려줌."""

    @abstractmethod
    def resolve(self, shelter_id: str, group_ids: list[str], operator_id: str, at: datetime) -> int:
        """쉼터의 처리 전 묶음 중 지정한 것을 처리 완료로 표시함. 반환값: 처리한 수."""

    @abstractmethod
    def save_daily_check(self, result: DailyCheckResult) -> bool:
        """일일 점검 결과를 run_id 멱등으로 저장함. 반환값: 새로 저장했으면 True."""

    @abstractmethod
    def latest_daily_check(self) -> DailyCheckResult | None:
        """가장 최근 일일 점검 결과. 없으면 None."""


class PhotoKeyPort(Protocol):
    """사진 저장소(서명된 올리기 주소 · 존재 확인) 계약."""

    @abstractmethod
    def issue_upload_keys(self, count: int, content_type: str, ttl_seconds: int) -> list[PhotoUploadTicket]:
        """파일 하나 범위 · 짧은 기한 올리기 주소를 count개 발급함.

        예외: 저장소 서명 실패면 DependencyUnavailableError.
        """

    @abstractmethod
    def exists(self, photo_key: str) -> bool:
        """사진 키가 저장소에 있는지 확인함. 예외: 저장소 오류면 DependencyUnavailableError."""

    @abstractmethod
    def public_url(self, photo_key: str) -> str:
        """화면이 사진을 받을 주소."""


class GpxParserPort(Protocol):
    """경로 파일(GPX) 해석 계약."""

    @abstractmethod
    def parse(self, data: bytes) -> ParsedGpx:
        """경로 점 목록 · 거리(km)를 돌려줌. 예외: 해석 불가 · 점 2개 미만이면 GpxInvalidError."""


class OperationLogPort(Protocol):
    """운영자 조작 기록(덧붙이기만) 계약."""

    @abstractmethod
    def append(self, entry: OperationEntry) -> None:
        """조작 기록 한 줄을 덧붙임."""


class BundleStoragePort(Protocol):
    """정적 묶음 파일 저장소(S3 + CDN, 로컬 폴더) 계약."""

    @abstractmethod
    def put(self, path: str, data: bytes, cache_control: str) -> StoredBundle:
        """묶음 파일을 올림. 예외: 저장 실패면 DependencyUnavailableError."""

    @abstractmethod
    def read(self, path: str) -> bytes | None:
        """묶음 파일을 읽음. 없으면 None."""

    @abstractmethod
    def invalidate(self, paths: list[str]) -> None:
        """CDN 캐시를 무효화함(목록 파일). CDN이 없는 환경이면 아무것도 하지 않음."""


class OutboxPort(Protocol):
    """아웃박스 계약(업무 저장과 같은 트랜잭션)."""

    @abstractmethod
    def append(self, record: OutboxRecord) -> None:
        """아웃박스에 PENDING 한 줄을 적음."""

    @abstractmethod
    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        """보낼 차례인 줄을 잠그고 읽음(다른 작업자는 건너뜀). 오래된 순."""

    @abstractmethod
    def mark_sent(self, event_id: str, sent_at: datetime) -> None:
        """보냄으로 표시함."""

    @abstractmethod
    def mark_failed(self, event_id: str, error: str, max_attempts: int) -> None:
        """시도 횟수 +1 · 마지막 오류를 적음. 최대 시도에 닿으면 FAILED로 둠."""


class ProcessedEventPort(Protocol):
    """처리한 사건 번호(멱등 소비) 계약."""

    @abstractmethod
    def try_mark(self, event_id: str, event_type: str) -> bool:
        """처음 보는 사건이면 기록하고 True, 이미 처리했으면 False."""


class EventPublisherPort(Protocol):
    """사건 주제 발행 계약(SNS)."""

    @abstractmethod
    def publish(self, event_type: str, body: dict[str, Any]) -> None:
        """사건 본문을 event_type 메시지 속성과 함께 발행함. 예외: 실패면 DependencyUnavailableError."""


class MessageSourcePort(Protocol):
    """구독 대기열 받기 계약(SQS)."""

    @abstractmethod
    def receive(self, max_messages: int, wait_seconds: int) -> list[tuple[str, str]]:
        """(받은 영수증, 본문) 목록을 받음. 없으면 빈 목록."""

    @abstractmethod
    def ack(self, receipt: str) -> None:
        """처리 끝난 메시지를 지움."""

    @abstractmethod
    def is_reachable(self) -> bool:
        """대기열에 연결할 수 있는지 확인함(/ready)."""


class RetentionPort(Protocol):
    """표준 보관 기간 정리 계약."""

    @abstractmethod
    def cleanup(self, policy: RetentionPolicy, now: datetime) -> CleanupResult:
        """보관 기간이 지난 행을 지움. 반환값: 표별 지운 행 수."""


class DatabaseHealthPort(Protocol):
    """DB 연결 확인 계약(/ready)."""

    @abstractmethod
    def is_reachable(self) -> bool:
        """DB에 간단한 질의가 되는지 확인함."""
