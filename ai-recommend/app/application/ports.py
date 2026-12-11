"""AI 추천 서비스 포트(인터페이스). 쓰는 쪽(application)이 소유하고 바깥 어댑터가 구현함."""
from abc import abstractmethod
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.application.models import (
    CircuitBreakerMetrics,
    ConfigSnapshot,
    GenerationResult,
    IndexSummary,
    LlmUsageSnapshot,
    OutboxChannel,
    OutboxRecord,
    ProfileOrder,
    QueueMetrics,
    RankingWeights,
    RecomputeJob,
    RecomputeTarget,
    RetentionPolicy,
    SentenceLookup,
    SentenceStatsMetrics,
    ServiceClaims,
    SharedBreakerState,
    TokenUsage,
)
from app.domain.entities import (
    CoupleInput,
    CourseCandidate,
    InputVersion,
    RagQuery,
    RankingInput,
    ReasonSentence,
    Recommendation,
    RetrievedChunk,
    ScoredCourse,
    SentenceKey,
    SentenceMaterial,
    WalkRecord,
)
from app.domain.enums import Season, TemplateReason, WeatherBand


class RecommendRepositoryPort(Protocol):
    """부부 입력 · 후보 · 날씨 구간 · 걷기 이력 · 순위 결과 · 비교 묶음을 ai_recommend_db에 읽고 쓰는 계약.

    입력 전제: 쓰기 메서드는 UnitOfWorkPort.transaction() 안에서 호출. 부부는 pseudonym_id로만 다룸.
    예외: DB 연결 실패는 AiRecommendError(DB_UNAVAILABLE, 503).
    """

    @abstractmethod
    def find_profile_order(self, pseudonym_id: str) -> ProfileOrder:
        """저장 프로필 판 · 철회한 동의 판(없으면 None)을 반환함. 부수효과 없음."""

    @abstractmethod
    def save_couple_input(self, couple: CoupleInput) -> None:
        """부부 입력을 저장 · 갱신함(이력 판은 유지). REPLACE INTO 금지(FK 연쇄 삭제)."""

    @abstractmethod
    def list_candidate_regions(self) -> list[str]:
        """후보를 받은 적 있는 지역 코드 목록."""

    @abstractmethod
    def get_candidate_version(self, region_code: str) -> int | None:
        """지역 후보 판 번호. 받은 적 없으면 None. 후보 0개여도 판은 유지(DA-7)."""

    @abstractmethod
    def replace_candidates(self, region_code: str, candidates: list[CourseCandidate], candidate_version: int) -> None:
        """지역 후보를 새 판으로 통째 교체하고 판 번호를 지역 단위 표에 기록함."""

    @abstractmethod
    def save_weather_band(self, region_code: str, weather_band: WeatherBand, season: Season,
                          base_time: datetime) -> bool:
        """base_time이 저장값보다 새 것일 때만 갱신함. 반환값: 갱신했으면 True."""

    @abstractmethod
    def record_walk(self, record: WalkRecord) -> bool:
        """걷기 이력 1건 저장(outing_id 고유) + 이력 판 + 1. 부부 입력이 없으면 저장하지 않고 False(NFR-C07)."""

    @abstractmethod
    def list_recompute_targets(self, region_code: str | None, pseudonym_id: str | None) -> list[RecomputeTarget]:
        """부부 입력이 있는 재계산 대상. pseudonym_id만 주면 그 부부의 추천 지역들."""

    @abstractmethod
    def load_ranking_input(self, pseudonym_id: str, region_code: str) -> RankingInput | None:
        """꺼낸 시점 현재 입력. 부부 입력 · 날씨 구간 · 후보 판이 없으면 None."""

    @abstractmethod
    def exists_result(self, pseudonym_id: str, region_code: str, input_version: InputVersion) -> bool:
        """같은 입력 판 묶음의 결과가 이미 있는지(재계산 멱등)."""

    @abstractmethod
    def get_or_assign_comparison_group(self, pseudonym_id: str, ratio: float) -> bool:
        """저장 배정이 있으면 그대로, 없으면 가명 번호 해시로 정해 저장함."""

    @abstractmethod
    def save_result(self, recommendation: Recommendation) -> bool:
        """(가명 번호, 지역) 결과를 교체함. 저장 직전 부부 입력이 없으면 저장하지 않고 False."""

    @abstractmethod
    def delete_couple_data(self, pseudonym_id: str, withdrawn_consent_version: int) -> int:
        """부부 5개 표 삭제 + 철회 기록 저장(E-2 ALL). 반환값: 삭제 행 수."""

    @abstractmethod
    def delete_walk_history(self, pseudonym_id: str) -> int:
        """위치 동의 철회(DA-13): 그 부부 walk_record만 삭제 + 이력 판 + 1. 반환값: 삭제 행 수."""

    @abstractmethod
    def ping(self) -> bool:
        """가벼운 연결 확인. 실패해도 예외 대신 False."""


class SentenceRepositoryPort(Protocol):
    """조합 키별 이유 문장 · 코스 재료를 다루는 계약(부부 정보 없음). save만 쓰기(트랜잭션 안)."""

    @abstractmethod
    def get_status(self, key: SentenceKey) -> SentenceLookup:
        """저장 상태 + 저장 지문 · 지시문 판."""

    @abstractmethod
    def find_keys_to_regenerate(self, region_code: str) -> list[SentenceKey]:
        """지역 후보 코스 × 현재 날씨 구간 × 단계 1 ~ 3 × 계절 키(지문이 같으면 서비스가 재사용으로 끝냄)."""

    @abstractmethod
    def find_missing_keys(self, region_code: str, weather_band: WeatherBand, season: Season) -> list[SentenceKey]:
        """새 날씨 구간 조합 중 저장 문장이 없는 키."""

    @abstractmethod
    def load_course_material(self, course_id: str) -> CourseCandidate | None:
        """후보 표의 코스 재료(시설 이름 포함). 없으면 None."""

    @abstractmethod
    def save(self, sentence: ReasonSentence) -> None:
        """조합 키로 저장 · 갱신. AI 문장이면 근거 칸 5개 필수(DB CHECK)."""

    @abstractmethod
    def list_retry_keys(self, reasons: frozenset[TemplateReason]) -> list[SentenceKey]:
        """주어진 틀 사유로 저장된 조합 키."""

    @abstractmethod
    def find_keys_for_rag_refresh(self, course_ids: list[str], include_all: bool) -> list[SentenceKey]:
        """색인 게시 뒤 다시 볼 키. include_all이면 후보의 모든 코스, 아니면 course_ids 코스."""

    @abstractmethod
    def collect_stats(self) -> SentenceStatsMetrics:
        """종류 · 사유별 건수. reuse_hit_ratio는 None(서비스가 사용량 값으로 채움)."""


class RetrieverPort(Protocol):
    """RAG 근거 찾기 계약(권한 · 범위 필터 → Vector + BM25 → 가중 융합). 작업자 전용."""

    @abstractmethod
    def retrieve(self, query: RagQuery) -> list[RetrievedChunk]:
        """필터 통과 근거 최대 Top-K개(융합 점수 내림차순). 0건이면 빈 목록.

        예외: 게시 세대 없음 · 임베딩 실패 → AiRecommendError(RAG_UNAVAILABLE, 503).
        부수효과: 조회문 임베딩 외부 호출 1회, 포인터가 바뀌었으면 새 세대를 다시 엶.
        """

    @abstractmethod
    def active_generation(self) -> str | None:
        """활성 세대 이름(없으면 None). 외부 호출 없음."""


class DocumentIndexerPort(Protocol):
    """RAG 색인 만들기 · 게시 계약. 배치 명령 전용."""

    @abstractmethod
    def index_all(self, full: bool, dry_run: bool) -> IndexSummary:
        """sources.yaml 원본을 색인해 새 세대로 게시함. 변경 없으면 아무것도 쓰지 않음.

        예외: OCR 필요 · 임베딩 실패 · 검증 실패 → AiRecommendError(RAG_INDEX_FAILED, 500), 포인터는 이전 세대 유지.
        """


class RetentionPort(Protocol):
    """보관 기간 정리 계약(DA-6)."""

    @abstractmethod
    def purge_expired(self, now: datetime, policy: RetentionPolicy) -> dict[str, int]:
        """표별 짧은 트랜잭션으로 기한 지난 행 삭제. 반환값: 표별 삭제 건수."""


class RankingPort(Protocol):
    """안전 필터를 통과한 후보 안의 순서만 정하는 계약(LLM 사용 안 함)."""

    @abstractmethod
    def rank(self, ranking_input: RankingInput, weights: RankingWeights) -> list[ScoredCourse]:
        """점수 0 ~ 1 내림차순(후보 0개면 빈 목록). 같은 입력이면 같은 결과. 가중치 키가 없으면 0."""

    @abstractmethod
    def model_name(self) -> str:
        """순위 구현 이름 · 판(PipelineMetadata.model_used)."""


class LanguageModelPort(Protocol):
    """이유 문장 한 개를 만드는 계약(작업자 전용, 화면 경로 아님)."""

    @abstractmethod
    def generate_reason(self, material: SentenceMaterial, evidence: list[RetrievedChunk], feedback: str,
                        prompt_version: str) -> GenerationResult:
        """외부 LLM을 1회 호출함. 재시도 · 인용 검증은 하지 않음(서비스 몫).

        입력 전제: material은 허용 목록 항목만, evidence는 1건 이상, feedback은 첫 작성이면 빈 문자열.
        예외: LanguageModelError(CIRCUIT_OPEN · ALLOWLIST_VIOLATION · RETRYABLE · FAILED · INVALID_OUTPUT).
        부수효과: 차단기 · 요청 제한 상태 갱신, 보낸 본문을 시험용 기록에 남김.
        """

    @abstractmethod
    def circuit_state(self) -> CircuitBreakerMetrics:
        """LLM 호출 없이 차단기 상태만 반환함."""

    @abstractmethod
    def model_name(self) -> str:
        """업체/모델 이름(예: groq/openai/gpt-oss-20b)."""


class LlmUsagePort(Protocol):
    """월 LLM 사용량 · 비용 누적 계약(NFR-X07). 예외: DB 연결 실패는 AiRecommendError(503)."""

    @abstractmethod
    def get_usage(self, month: str) -> LlmUsageSnapshot:
        """그 달 누적값. 기록이 없으면 0으로 채운 값."""

    @abstractmethod
    def add_call(self, month: str, token_usage: TokenUsage | None, cost_usd: float, latency_ms: int,
                 call_count: int) -> LlmUsageSnapshot:
        """호출이 일어났을 때만(성공 · 실패 모두) 누적하고 누적 후 값을 반환함."""

    @abstractmethod
    def record_request(self, month: str, reused: bool) -> None:
        """문장 만들기 요청 1건 기록(reused면 재사용 적중). 재사용 적중률 집계용."""


class BreakerStatePort(Protocol):
    """LLM 차단기 상태 공유 계약(작업자가 쓰고 API 지표가 읽음). 예외: DB 연결 실패는 AiRecommendError(503)."""

    @abstractmethod
    def save(self, state: SharedBreakerState) -> None:
        """차단기 키 1개의 현재 상태를 덮어씀(마지막으로 바뀐 작업자 값이 남음)."""

    @abstractmethod
    def load(self, breaker_key: str) -> SharedBreakerState | None:
        """저장된 상태. 한 번도 바뀐 적 없으면 None."""


class RecomputeQueuePort(Protocol):
    """재계산 대기열 계약. DB 트랜잭션과 묶이지 않음(남은 작업은 작업자 멱등으로 흡수)."""

    @abstractmethod
    def enqueue(self, job: RecomputeJob) -> None:
        """작업 1건 보내기. 예외: 실패면 AiRecommendError(QUEUE_UNAVAILABLE, 503)."""

    @abstractmethod
    def ping(self) -> bool:
        """연결 확인(실패 False)."""

    @abstractmethod
    def get_metrics(self) -> QueueMetrics:
        """대기 건수 · 가장 오래된 나이 · 실패 대기열 건수."""


class UnitOfWorkPort(Protocol):
    """트랜잭션 묶음 계약(결정 ①). with 블록 안의 저장소가 같은 연결을 씀. 중첩은 바깥에 합류."""

    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]:
        """정상 종료면 커밋, 예외면 롤백 후 예외를 그대로 올림."""


class ClockPort(Protocol):
    """시각 · 대기 계약(시험에서는 기다리지 않는 가짜)."""

    @abstractmethod
    def now(self) -> datetime:
        """시간대 포함 현재 시각(UTC)."""

    @abstractmethod
    def sleep(self, seconds: float) -> None:
        """재시도 대기."""


class ServiceTokenVerifierPort(Protocol):
    """내부 서비스 토큰(JWT) 확인 계약. 부수효과 없음."""

    @abstractmethod
    def verify(self, authorization: str | None, required_scope: str) -> ServiceClaims:
        """토큰 없음 · 만료 · 서명 불일치 → UNAUTHORIZED 401, scope 없음 → FORBIDDEN 403."""


class OutboxPort(Protocol):
    """아웃박스 계약(common-base 표준). 예외: DB 연결 실패는 AiRecommendError(503)."""

    @abstractmethod
    def append(self, record: OutboxRecord) -> None:
        """트랜잭션 안에서 호출. event_id 중복이면 추가 안 함."""

    @abstractmethod
    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        """PENDING을 occurred_at 순 최대 limit건 꺼내고 행을 잠금(트랜잭션 안)."""

    @abstractmethod
    def mark_sent(self, event_ids: list[UUID], clear_payload: bool = False) -> None:
        """발행 완료 표시."""

    @abstractmethod
    def mark_failed(self, event_id: UUID, reason: str, give_up: bool) -> None:
        """실패 기록. give_up이면 FAILED(경보 대상, NFR-V06)."""


class ProcessedEventPort(Protocol):
    """처리한 사건 번호 계약(멱등 소비)."""

    @abstractmethod
    def is_processed(self, event_id: UUID) -> bool:
        """이미 처리한 사건인지. 읽기 전용."""

    @abstractmethod
    def mark_processed(self, event_id: UUID, event_type: str) -> None:
        """사건 반영과 같은 트랜잭션에서 기록. 이미 있으면 무시."""


class EventPublisherPort(Protocol):
    """사건 발행 계약(최소 한 번)."""

    @abstractmethod
    def publish(self, record: OutboxRecord) -> None:
        """사건 주제로 발행. 예외: 실패 · 시간 초과면 AiRecommendError(503)."""


class ConfigPort(Protocol):
    """설정 저장소 계약. 못 읽으면 마지막 값, 한 번도 못 읽었으면 AiRecommendError(503)."""

    @abstractmethod
    def get_snapshot(self, keys: list[str]) -> ConfigSnapshot:
        """요청 키의 값 묶음. 예외: 키가 없으면 AiRecommendError(INTERNAL_ERROR, 500)."""
