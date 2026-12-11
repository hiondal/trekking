"""회원 서비스 포트(추상 인터페이스). 구현체는 바깥 계층에 두고 bootstrap에서만 생성함."""
from abc import abstractmethod
from collections.abc import Mapping
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Any, Protocol

from app.application.models.auth import (
    IssuedToken,
    OperatorAccount,
    RefreshTokenInfo,
    TokenClaims,
    TokenPair,
)
from app.application.models.messaging import OutboxChannel, OutboxRecord, QueueMessage, SmsSendResult
from app.application.models.policy import ConfigSnapshot, RetentionPolicy
from app.domain.entities import (
    AuditEntry,
    Child,
    ChildConnection,
    ChildLinkKey,
    ConsentRecord,
    ConsentTerms,
    Couple,
    Device,
    Person,
    RightsRequest,
    SmsLogEntry,
    VerificationCode,
    VisibilitySetting,
)
from app.domain.enums import (
    CodePurpose,
    ConnectionStatus,
    ConsentRecordKind,
    ConsentRecordStatus,
    ConsentType,
    RightsRequestStatus,
    SmsKind,
    TokenKind,
)


class ClockPort(Protocol):
    """현재 시각 공급(NOW() 대신 주입 시계)."""

    @abstractmethod
    def now(self) -> datetime:
        """입력: 없음 / 반환: UTC 기준 현재 시각(tz 포함) / 예외: 없음 / 부수효과: 없음."""


class RandomPort(Protocol):
    """번호 · 열쇠 · 식별자 난수 공급."""

    @abstractmethod
    def numeric_code(self, length: int) -> str:
        """입력: 자릿수 / 반환: 숫자로만 된 일회용 번호 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def token_hex(self, nbytes: int) -> str:
        """입력: 바이트 수 / 반환: 16진 난수 문자열 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def new_id(self) -> str:
        """입력: 없음 / 반환: 새 UUID 문자열 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def choice(self, items: list[str]) -> str:
        """입력: 후보 목록 / 반환: 그중 하나 / 예외: 빈 목록이면 IndexError / 부수효과: 없음."""


class UnitOfWorkPort(Protocol):
    """한 트랜잭션 경계."""

    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]:
        """입력: 없음 / 반환: with 블록 동안 같은 DB 트랜잭션을 여는 문맥 / 예외: 블록 안 예외는 되돌린 뒤 다시 던짐 /
        부수효과: 정상 종료 시 확정(commit)."""


class ConfigPort(Protocol):
    """설정 표 읽기(프로세스 안 캐시)."""

    @abstractmethod
    def get_snapshot(self) -> ConfigSnapshot:
        """입력: 없음 / 반환: 설정 표 전체 값 묶음 / 예외: DB 오류 시 SQLAlchemyError / 부수효과: 캐시 기한 뒤 다시 읽음."""


class SecretHasherPort(Protocol):
    """비밀 값 해시(핀 · 일회용 번호 · 열쇠 · 갱신 토큰). 원문은 저장하지 않음."""

    @abstractmethod
    def hash_secret(self, secret: str) -> str:
        """입력: 비밀 원문 / 반환: 느린 해시(소금 포함) / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def verify_secret(self, secret: str, hashed: str) -> bool:
        """입력: 원문 · 저장 해시 / 반환: 일치 여부 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def digest(self, value: str) -> str:
        """입력: 긴 난수 값(열쇠 · 토큰) / 반환: 빠른 키 해시(HMAC) / 예외: 없음 / 부수효과: 없음."""


class CoupleRepositoryPort(Protocol):
    """부부 · 사람 저장소(전화번호 · 연령대 · 걸음 빠르기는 저장소 안에서 암호화)."""

    @abstractmethod
    def add_couple(self, couple: Couple) -> None:
        """입력: 새 부부 / 반환: 없음 / 예외: 가명 번호 중복 시 IntegrityError / 부수효과: couple 행 추가."""

    @abstractmethod
    def get_couple(self, couple_id: str, for_update: bool = False) -> Couple | None:
        """입력: 부부 번호 · 잠금 여부 / 반환: 부부 또는 None / 예외: 없음 / 부수효과: for_update면 행 잠금."""

    @abstractmethod
    def find_couple_by_child(self, child_id: str) -> Couple | None:
        """입력: 자녀 번호 / 반환: 그 자녀가 대리등록한 가장 최근 부부 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def update_couple(self, couple: Couple) -> None:
        """입력: 바뀐 부부 / 반환: 없음 / 예외: 없음 / 부수효과: couple 행 갱신."""

    @abstractmethod
    def delete_couple(self, couple_id: str) -> None:
        """입력: 부부 번호 / 반환: 없음 / 예외: 없음 / 부수효과: couple 행 삭제."""

    @abstractmethod
    def add_person(self, person: Person) -> None:
        """입력: 새 사람 / 반환: 없음 / 예외: 번호 중복 시 IntegrityError / 부수효과: person 행 추가."""

    @abstractmethod
    def get_person(self, person_id: str, for_update: bool = False) -> Person | None:
        """입력: 사람 번호 · 잠금 여부 / 반환: 사람 또는 None / 예외: 없음 / 부수효과: for_update면 행 잠금."""

    @abstractmethod
    def find_person_by_phone(self, phone_number: str) -> Person | None:
        """입력: 전화번호 원문 / 반환: 검색 해시로 찾은 사람 또는 None / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def list_persons_by_couple(self, couple_id: str) -> list[Person]:
        """입력: 부부 번호 / 반환: 부부의 사람 목록 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def list_persons_by_child(self, child_id: str, unpaired_only: bool = False) -> list[Person]:
        """입력: 자녀 번호 · 부부 미지정만 여부 / 반환: 대리등록한 사람 목록 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def update_person(self, person: Person) -> None:
        """입력: 바뀐 사람 / 반환: 없음 / 예외: 없음 / 부수효과: person 행 갱신."""

    @abstractmethod
    def delete_person(self, person_id: str) -> None:
        """입력: 사람 번호 / 반환: 없음 / 예외: 없음 / 부수효과: person 행과 딸린 기기 · 번호 · 연결 · 공개 설정 삭제."""

    @abstractmethod
    def list_notice_targets(self, notice_until: datetime) -> list[Person]:
        """입력: 삭제 예정 시각 상한 / 반환: 첫 시작 · 안내 전이고 예정 시각이 상한 이전인 사람 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def list_expired_pending(self, now: datetime) -> list[Person]:
        """입력: 현재 시각 / 반환: 삭제 예정 시각이 지났고 첫 시작 안 한 사람 / 예외: 없음 / 부수효과: 없음."""


class ChildRepositoryPort(Protocol):
    """자녀 · 링크 열쇠 · 연결 요청 · 공개 설정 저장소."""

    @abstractmethod
    def add_child(self, child: Child) -> None:
        """입력: 새 자녀 / 반환: 없음 / 예외: 번호 중복 시 IntegrityError / 부수효과: child 행 추가."""

    @abstractmethod
    def get_child(self, child_id: str) -> Child | None:
        """입력: 자녀 번호 / 반환: 자녀 또는 None / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def find_child_by_phone(self, phone_number: str) -> Child | None:
        """입력: 전화번호 원문 / 반환: 자녀 또는 None / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def update_child(self, child: Child) -> None:
        """입력: 바뀐 자녀 / 반환: 없음 / 예외: 없음 / 부수효과: child 행 갱신."""

    @abstractmethod
    def add_link_key(self, key: ChildLinkKey) -> None:
        """입력: 새 링크 열쇠 기록(해시만) / 반환: 없음 / 예외: 없음 / 부수효과: child_link_key 행 추가."""

    @abstractmethod
    def get_link_key(self, key_id: str) -> ChildLinkKey | None:
        """입력: 열쇠 번호 / 반환: 열쇠 기록 또는 None / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def update_link_key(self, key: ChildLinkKey) -> None:
        """입력: 바뀐 열쇠 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 갱신."""

    @abstractmethod
    def revoke_link_keys(self, child_id: str, now: datetime) -> int:
        """입력: 자녀 번호 · 시각 / 반환: 폐기한 열쇠 수 / 예외: 없음 / 부수효과: 유효 열쇠에 폐기 시각 기록."""

    @abstractmethod
    def add_connection(self, connection: ChildConnection) -> None:
        """입력: 새 연결 요청 / 반환: 없음 / 예외: 진행 중 중복 시 IntegrityError / 부수효과: 행 추가."""

    @abstractmethod
    def get_connection(self, request_id: str, for_update: bool = False) -> ChildConnection | None:
        """입력: 요청 번호 · 잠금 여부 / 반환: 연결 요청 또는 None / 예외: 없음 / 부수효과: for_update면 행 잠금."""

    @abstractmethod
    def update_connection(self, connection: ChildConnection) -> None:
        """입력: 바뀐 연결 요청 / 반환: 없음 / 예외: 없음 / 부수효과: 행 갱신."""

    @abstractmethod
    def list_connections(self, child_id: str | None = None, parent_ids: list[str] | None = None,
                         status: ConnectionStatus | None = None) -> list[ChildConnection]:
        """입력: 자녀 · 부모님 목록 · 상태 거름 / 반환: 요청 시각 순 연결 요청 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def get_visibility(self, parent_id: str, child_id: str) -> VisibilitySetting | None:
        """입력: 부모님 · 자녀 번호 / 반환: 공개 설정 또는 None / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def save_visibility(self, setting: VisibilitySetting) -> None:
        """입력: 공개 설정 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가 또는 갱신."""

    @abstractmethod
    def list_visibility(self, parent_ids: list[str]) -> list[VisibilitySetting]:
        """입력: 부모님 번호 목록 / 반환: 공개 설정 목록 / 예외: 없음 / 부수효과: 없음."""


class VerificationRepositoryPort(Protocol):
    """확인번호 · 시작번호 저장소(번호는 해시만)."""

    @abstractmethod
    def add(self, code: VerificationCode) -> None:
        """입력: 새 번호 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가."""

    @abstractmethod
    def latest(self, purpose: CodePurpose, phone_number: str | None = None,
               child_id: str | None = None) -> VerificationCode | None:
        """입력: 용도 · 번호 또는 자녀 / 반환: 폐기되지 않은 가장 최근 기록(잠금) / 예외: 없음 / 부수효과: 행 잠금."""

    @abstractmethod
    def update(self, code: VerificationCode) -> None:
        """입력: 바뀐 번호 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 갱신."""

    @abstractmethod
    def revoke_active(self, purpose: CodePurpose, now: datetime, phone_number: str | None = None,
                      child_id: str | None = None) -> int:
        """입력: 용도 · 번호 또는 자녀 · 시각 / 반환: 폐기 수 / 예외: 없음 / 부수효과: 미사용 번호에 폐기 시각 기록."""

    @abstractmethod
    def count_issued(self, purpose: CodePurpose, phone_number: str, since: datetime | None = None) -> int:
        """입력: 용도 · 번호 · 시작 시각(없으면 전체) / 반환: 발급 수 / 예외: 없음 / 부수효과: 없음."""


class DeviceRepositoryPort(Protocol):
    """기기 저장소."""

    @abstractmethod
    def add(self, device: Device) -> None:
        """입력: 새 기기 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가."""

    @abstractmethod
    def get(self, device_id: str, for_update: bool = False) -> Device | None:
        """입력: 기기 번호 · 잠금 여부 / 반환: 기기 또는 None / 예외: 없음 / 부수효과: for_update면 행 잠금."""

    @abstractmethod
    def list_by_persons(self, person_ids: list[str]) -> list[Device]:
        """입력: 사람 번호 목록 / 반환: 그 사람들의 기기 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def update(self, device: Device) -> None:
        """입력: 바뀐 기기 / 반환: 없음 / 예외: 없음 / 부수효과: 행 갱신."""


class RevocationListPort(Protocol):
    """끊긴 기기 폐기 목록(운영은 API Gateway 공유 목록, 로컬은 기기 표)."""

    @abstractmethod
    def revoke(self, device_id: str, revoked_at: datetime) -> None:
        """입력: 기기 번호 · 시각 / 반환: 없음 / 예외: 없음 / 부수효과: 폐기 목록에 등록."""

    @abstractmethod
    def is_revoked(self, device_id: str) -> bool:
        """입력: 기기 번호 / 반환: 폐기 여부 / 예외: 없음 / 부수효과: 없음."""


class TokenIssuerPort(Protocol):
    """토큰 발급(ES256)."""

    @abstractmethod
    def issue_parent_tokens(self, person_id: str, couple_id: str, device_id: str,
                            access_ttl_seconds: int, refresh_ttl_days: int) -> TokenPair:
        """입력: 사람 · 부부 · 기기 · 기한 / 반환: 접근 + 갱신 토큰 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def issue_setup_token(self, person_id: str, couple_id: str, device_id: str, ttl_seconds: int) -> IssuedToken:
        """입력: 사람 · 부부 · 기기 · 기한 / 반환: 동의 · 핀 설정 전용 토큰 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def issue_child_link_key(self, key_id: str, child_id: str, scopes: list[str], accepted_parent_ids: list[str],
                             expires_at: datetime, couple_id: str | None = None) -> str:
        """입력: 열쇠 번호 · 자녀 · 범위 · 수락 부모님 · 만료 · 부부 번호 / 반환: 링크 열쇠 원문 / 예외: 없음 / 부수효과: 없음.

        부부 번호는 나들이 서비스가 자녀 링크 열쇠를 검증할 때 필수로 읽는 클레임(나들이 yaml childLinkKey).
        자녀가 등록한 부모님이 아직 부부로 묶이지 않았으면 None이고 이때는 클레임에 싣지 않음.
        """

    @abstractmethod
    def issue_operator_token(self, operator_id: str, roles: list[str], ttl_seconds: int) -> IssuedToken:
        """입력: 운영자 · 역할 · 기한 / 반환: 운영자 토큰 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def read_refresh_token(self, token: str) -> RefreshTokenInfo | None:
        """입력: 갱신 토큰 원문 / 반환: 서명 · 기한이 맞으면 정보, 아니면 None / 예외: 없음 / 부수효과: 없음."""


class TokenVerifierPort(Protocol):
    """요청 토큰 검증(로컬 JWT 직접 검증 또는 게이트웨이 클레임 머리 읽기)."""

    @abstractmethod
    def verify(self, headers: Mapping[str, str], kinds: set[TokenKind]) -> TokenClaims:
        """입력: 요청 머리 · 허용 토큰 종류 / 반환: 클레임 / 예외: 실패 시 MemberError(401) / 부수효과: 없음."""


class ConsentRepositoryPort(Protocol):
    """동의 판 · 동의 기록 저장소(기록은 추가 전용)."""

    @abstractmethod
    def current_terms(self, types: list[ConsentType], now: datetime) -> list[ConsentTerms]:
        """입력: 동의 종류 · 시각 / 반환: 종류별 시행 중인 최신 판 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def add_record(self, record: ConsentRecord) -> None:
        """입력: 동의 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가(주체는 암호화)."""

    @abstractmethod
    def list_records(self, person_id: str, kind: ConsentRecordKind | None = None) -> list[ConsentRecord]:
        """입력: 사람 · 종류 / 반환: 기록 시각 순 기록 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def latest_status(self, person_id: str, consent_type: ConsentType) -> ConsentRecordStatus | None:
        """입력: 사람 · 동의 종류 / 반환: 가장 최근 약관 동의 상태 또는 None / 예외: 없음 / 부수효과: 없음."""


class AuditLogRepositoryPort(Protocol):
    """감사 기록 저장소(추가 전용)."""

    @abstractmethod
    def add(self, entry: AuditEntry) -> None:
        """입력: 감사 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가."""

    @abstractmethod
    def count_since(self, action: str, target_id: str, since: datetime) -> int:
        """입력: 한 일 · 대상 · 시작 시각 / 반환: 기록 수 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def latest_time(self, action: str, target_id: str) -> datetime | None:
        """입력: 한 일 · 대상 / 반환: 가장 최근 기록 시각 / 예외: 없음 / 부수효과: 없음."""


class RightsRequestRepositoryPort(Protocol):
    """권리 요청 저장소."""

    @abstractmethod
    def next_sequence(self, prefix: str) -> int:
        """입력: 요청 번호 앞부분 / 반환: 그날 다음 순번 / 예외: 없음 / 부수효과: 같은 날 범위 잠금."""

    @abstractmethod
    def add(self, request: RightsRequest) -> None:
        """입력: 권리 요청 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가."""

    @abstractmethod
    def get(self, request_id: str, for_update: bool = False) -> RightsRequest | None:
        """입력: 요청 번호 · 잠금 여부 / 반환: 요청 또는 None / 예외: 없음 / 부수효과: for_update면 행 잠금."""

    @abstractmethod
    def list(self, status: RightsRequestStatus | None) -> list[RightsRequest]:
        """입력: 상태 거름 / 반환: 받은 시각 순 요청 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def update(self, request: RightsRequest) -> None:
        """입력: 바뀐 요청 / 반환: 없음 / 예외: 없음 / 부수효과: 행 갱신."""


class SmsGatewayPort(Protocol):
    """바깥 문자 발송(재시도 · 차단기는 어댑터 안)."""

    @abstractmethod
    def send(self, to_phone: str, text: str) -> SmsSendResult:
        """입력: 받는 번호 · 문구 / 반환: 성공 여부 · 실패 사유 / 예외: 없음(실패는 결과로 반환) / 부수효과: 문자 발송."""


class SmsLogRepositoryPort(Protocol):
    """문자 발송 기록 저장소."""

    @abstractmethod
    def add(self, entry: SmsLogEntry) -> None:
        """입력: 발송 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가."""

    @abstractmethod
    def latest_for_person(self, person_id: str, kind: SmsKind) -> SmsLogEntry | None:
        """입력: 사람 · 문자 종류 / 반환: 가장 최근 기록 / 예외: 없음 / 부수효과: 없음."""

    @abstractmethod
    def delete_by_person(self, person_id: str) -> int:
        """입력: 사람 번호 / 반환: 지운 수 / 예외: 없음 / 부수효과: 그 사람 발송 기록 삭제."""


class OutboxPort(Protocol):
    """아웃박스 저장소(업무 변경과 같은 트랜잭션에 적재)."""

    @abstractmethod
    def add(self, record: OutboxRecord) -> None:
        """입력: 아웃박스 기록 / 반환: 없음 / 예외: 없음 / 부수효과: 행 추가(sealed_fields 값은 암호화)."""

    @abstractmethod
    def fetch_pending(self, channels: list[OutboxChannel], limit: int) -> list[OutboxRecord]:
        """입력: 경로 · 최대 건수 / 반환: 미처리 기록(복호화) / 예외: 없음 / 부수효과: FOR UPDATE SKIP LOCKED 잠금."""

    @abstractmethod
    def mark_sent(self, event_id: str, sent_at: datetime, clear_payload: bool) -> None:
        """입력: 사건 번호 · 시각 · 실림 지움 여부 / 반환: 없음 / 예외: 없음 / 부수효과: SENT 표시."""

    @abstractmethod
    def mark_retry(self, event_id: str, error: str) -> None:
        """입력: 사건 번호 · 사유 / 반환: 없음 / 예외: 없음 / 부수효과: 시도 횟수 증가, PENDING 유지."""

    @abstractmethod
    def mark_failed(self, event_id: str, error: str) -> None:
        """입력: 사건 번호 · 사유 / 반환: 없음 / 예외: 없음 / 부수효과: 시도 횟수 증가, FAILED 표시."""


class ProcessedEventPort(Protocol):
    """받은 사건 중복 제거."""

    @abstractmethod
    def mark_processed(self, event_id: str, event_type: str, now: datetime) -> bool:
        """입력: 사건 번호 · 종류 · 시각 / 반환: 처음이면 True, 이미 처리했으면 False / 예외: 없음 / 부수효과: 행 추가."""


class EventPublisherPort(Protocol):
    """사건 주제 발행."""

    @abstractmethod
    def publish(self, event_type: str, body: dict[str, Any]) -> None:
        """입력: 사건 종류 · 봉투 본문 / 반환: 없음 / 예외: 발행 실패 시 예외 / 부수효과: 주제에 발행(event_type 속성)."""


class QueueSubscriberPort(Protocol):
    """구독 대기열 받기."""

    @abstractmethod
    def receive(self, max_messages: int, wait_seconds: int) -> list[QueueMessage]:
        """입력: 최대 건수 · 대기 초 / 반환: 메시지 목록 / 예외: 대기열 오류 시 예외 / 부수효과: 가시성 시간 동안 숨김."""

    @abstractmethod
    def ack(self, receipt: str) -> None:
        """입력: 받은 표 / 반환: 없음 / 예외: 대기열 오류 시 예외 / 부수효과: 메시지 삭제."""


class RetentionPort(Protocol):
    """보관 기간 지난 기록 정리."""

    @abstractmethod
    def purge_expired(self, now: datetime, policy: RetentionPolicy) -> dict[str, int]:
        """입력: 시각 · 보관 기간 / 반환: 표별 지운 수 / 예외: 없음 / 부수효과: 기간 지난 행 삭제."""


class OperatorDirectoryPort(Protocol):
    """운영자 시드 계정 읽기(로컬 로그인 전용)."""

    @abstractmethod
    def find(self, operator_id: str) -> OperatorAccount | None:
        """입력: 운영자 번호 / 반환: 계정 또는 None / 예외: 시드 파일 형식 오류 시 ValueError / 부수효과: 없음."""


class HealthProbePort(Protocol):
    """백킹서비스 준비 확인."""

    @abstractmethod
    def check(self) -> dict[str, str]:
        """입력: 없음 / 반환: 항목별 'UP' 또는 'DOWN' / 예외: 없음 / 부수효과: 짧은 확인 호출."""



class MeasurementPort(Protocol):
    """측정 사건(NFR-U07 등) 기록. 운영은 로그 기반 지표(구조화 JSON 로그 → CloudWatch 지표)로 모음."""

    @abstractmethod
    def record(self, event_type: str, payload: dict[str, Any]) -> None:
        """입력: 측정 사건 종류 · 실림(사람 식별 정보 없음) / 반환: 없음 / 예외: 기록 실패 시 예외 / 부수효과: 지표 줄 1건 기록."""
