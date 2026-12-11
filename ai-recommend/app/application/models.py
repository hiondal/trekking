"""AI 추천 서비스 요청 · 응답 · 사건 · 오류 모델(DTO)과 계층 사이 값 객체."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.entities import CourseCandidate, InputVersion, RankedCourse, SentenceKey
from app.domain.enums import Season, SentenceStatus, TemplateReason, WeatherBand


# ───────────────────────── 오류 ─────────────────────────
class ErrorDetail(BaseModel):
    """칸별 오류 한 건."""

    field: str
    reason: str


class AiRecommendError(Exception):
    """계층 공통 오류(common-base ServiceError 모양).

    코드 · HTTP 상태: INVALID_RECOMPUTE_TARGET 400 · UNAUTHORIZED 401 · FORBIDDEN 403 · QUEUE_UNAVAILABLE 503 ·
    INTERNAL_ERROR 500 · DB_UNAVAILABLE 503 · RAG_UNAVAILABLE 503 · RAG_INDEX_FAILED 500.
    RAG_* 두 코드는 작업자 · 배치 안에서만 쓰고 HTTP로 나가지 않음.
    """

    def __init__(self, code: str, message: str, status_code: int = 500, details: list[ErrorDetail] | None = None,
                 extra: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []
        self.extra = extra or {}


class LlmErrorKind(StrEnum):
    """LLM 어댑터 오류 종류 → 서비스가 문장 틀 사유로 바꿈."""

    CIRCUIT_OPEN = "CIRCUIT_OPEN"  # 차단기 열림, 호출 0회 → CIRCUIT_OPEN 틀
    ALLOWLIST_VIOLATION = "ALLOWLIST_VIOLATION"  # 허용 목록 밖 칸, 보내지 않음 → GENERATION_FAILED
    RETRYABLE = "RETRYABLE"  # 3초 초과 · 일시 실패 · 429 → 재시도 뒤 GENERATION_FAILED
    FAILED = "FAILED"  # 그 밖 4xx → GENERATION_FAILED
    INVALID_OUTPUT = "INVALID_OUTPUT"  # JSON 형식 · 문장 2개 이상 → 재작성 뒤 CITATION_FAILED


class TokenUsage(BaseModel):
    """LLM 사용 토큰 수."""

    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class LanguageModelError(AiRecommendError):
    """LanguageModelPort 예외. called()가 True면 실제 호출이 일어나 사용량 누적 대상임."""

    def __init__(self, kind: LlmErrorKind, message: str, retry_after_seconds: float | None = None,
                 latency_ms: int = 0, token_usage: TokenUsage | None = None, was_called: bool = True) -> None:
        super().__init__("LLM_" + kind.value, message, 503)
        self.kind = kind
        self.retry_after_seconds = retry_after_seconds
        self.latency_ms = latency_ms
        self.token_usage = token_usage
        self._was_called = was_called

    def retryable(self) -> bool:
        """일시 실패(재시도 대상)인지 반환함."""
        return self.kind is LlmErrorKind.RETRYABLE

    def called(self) -> bool:
        """외부 LLM 호출이 실제로 일어났는지 반환함(차단기 열림 · 허용 목록 위반은 False)."""
        return self._was_called and self.kind not in (LlmErrorKind.CIRCUIT_OPEN, LlmErrorKind.ALLOWLIST_VIOLATION)


class ErrorResponse(BaseModel):
    """오류 응답 본문(4개 서비스 공통). trace_id = 응답 머리 X-Request-Id."""

    code: str
    message: str
    details: list[ErrorDetail] | None = None
    trace_id: str | None = None


# ───────────────────────── 상태 · 운영 API ─────────────────────────
class HealthResponse(BaseModel):
    """/health 응답. 바깥 의존을 확인하지 않음."""

    status: Literal["UP"] = "UP"
    service: str
    version: str
    checked_at: datetime


class ReadinessChecks(BaseModel):
    """/ready 의존 상태(자기 DB · 재계산 대기열만, LLM 상태 제외)."""

    database: Literal["UP", "DOWN"]
    recompute_queue: Literal["UP", "DOWN"]


class ReadinessResponse(BaseModel):
    """/ready 응답. NOT_READY면 HTTP 503."""

    status: Literal["READY", "NOT_READY"]
    checks: ReadinessChecks
    checked_at: datetime


class RecomputeRequest(BaseModel):
    """수동 재계산 요청. REGION이면 region, COUPLE이면 pseudonym_id 필수. 이름 · 전화번호는 받지 않음."""

    model_config = ConfigDict(extra="forbid")

    target_type: Literal["REGION", "COUPLE"]
    region: str | None = Field(default=None, max_length=40)
    pseudonym_id: str | None = Field(default=None, max_length=64)
    reason: Literal["OPERATOR_MANUAL", "SCHEDULED_JOB", "WEIGHT_CHANGED", "DATA_FIX"]
    requested_by: str = Field(max_length=64, min_length=1)

    @model_validator(mode="after")
    def check_target(self) -> RecomputeRequest:
        """대상 종류별 필수 칸을 확인함. 어기면 AiRecommendError(INVALID_RECOMPUTE_TARGET, 400)."""
        if self.target_type == "REGION" and not self.region:
            raise AiRecommendError("INVALID_RECOMPUTE_TARGET", "REGION 재계산에는 region이 필요함", 400,
                                   [ErrorDetail(field="region", reason="required")])
        if self.target_type == "COUPLE" and not self.pseudonym_id:
            raise AiRecommendError("INVALID_RECOMPUTE_TARGET", "COUPLE 재계산에는 pseudonym_id가 필요함", 400,
                                   [ErrorDetail(field="pseudonym_id", reason="required")])
        return self


class RecomputeAcceptedResponse(BaseModel):
    """재계산 접수 응답(202)."""

    request_id: str
    target_type: str
    target_couple_count: int = Field(ge=0)
    accepted_job_count: int = Field(ge=0)
    accepted_at: datetime


class LatencyStats(BaseModel):
    """LLM 호출 지연(밀리초)."""

    avg: int = Field(ge=0)
    p95: int = Field(ge=0)


class LlmUsageMetrics(BaseModel):
    """월 LLM 사용량 · 비용 지표."""

    month: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}$")
    model_used: str
    call_count: int = Field(ge=0)
    token_usage: TokenUsage
    cost_usd: float = Field(ge=0)
    monthly_cap_usd: float = Field(ge=0)
    cost_ratio: float = Field(ge=0)
    alert_threshold_ratio: float
    throttled: bool
    latency_ms: LatencyStats


class CircuitBreakerMetrics(BaseModel):
    """LLM 차단기 상태."""

    state: Literal["CLOSED", "OPEN", "HALF_OPEN"]
    recent_failure_count: int = Field(ge=0)
    opened_at: datetime | None = None


class SentenceStatsMetrics(BaseModel):
    """이유 문장 종류 · 틀 사유 통계."""

    total_count: int = Field(ge=0)
    ai_count: int = Field(ge=0)
    template_count: int = Field(ge=0)
    fallback_ratio: float = Field(ge=0, le=1)
    reuse_hit_ratio: float | None = Field(default=None, ge=0, le=1)
    template_reason_counts: dict[str, int]


class QueueMetrics(BaseModel):
    """재계산 대기열 상태."""

    pending_job_count: int = Field(ge=0)
    oldest_job_age_seconds: int = Field(ge=0)
    dead_letter_count: int | None = Field(default=None, ge=0)


class MetricsResponse(BaseModel):
    """/internal/metrics 응답."""

    generated_at: datetime
    llm_usage: LlmUsageMetrics
    circuit_breaker: CircuitBreakerMetrics
    sentence_stats: SentenceStatsMetrics
    recompute_queue: QueueMetrics


class PipelineMetadata(BaseModel):
    """E-7 · E-9 에 싣는 처리 경로 기록(NFR-COMM-080a)."""

    source: Literal["RULE_SCORE", "LLM", "TEMPLATE"]
    model_used: str | None
    prompt_version: str | None = None
    latency_ms: int = Field(ge=0)
    attempt_count: int = Field(default=0, ge=0, le=3)
    token_usage: TokenUsage | None = None


# ───────────────────────── 사건 ─────────────────────────
class EventEnvelope(BaseModel):
    """모든 사건 공통 머리. 받는 사건은 쓰는 칸만 정의하고 나머지는 무시함(extra="ignore")."""

    model_config = ConfigDict(extra="ignore")

    event_id: UUID
    event_type: str
    schema_version: int = Field(default=1, ge=1)
    occurred_at: datetime


def new_envelope_fields(event_type: str, occurred_at: datetime) -> dict[str, Any]:
    """발행 사건의 공통 머리 값(새 사건 번호 · 판 1)을 만듦."""
    return {"event_id": uuid.uuid4(), "event_type": event_type, "schema_version": 1, "occurred_at": occurred_at}


class RecommendationComputedEvent(EventEnvelope):
    """[E-7] 순위 저장 뒤 발행."""

    pseudonym_id: str
    region_code: str
    rankings: list[RankedCourse]
    computed_at: datetime
    input_version: InputVersion
    weight_version: str
    metadata: PipelineMetadata


class RecommendationDeletedEvent(EventEnvelope):
    """[E-8] E-2(ALL 범위) 처리 뒤 발행."""

    pseudonym_id: str
    deleted_at: datetime
    cause_event_id: UUID | None = None


class ReasonSentencePublishedEvent(EventEnvelope):
    """[E-9] 이유 문장 · 문장 틀 표시 저장 뒤 발행. 근거 · 인용문은 싣지 않음(R-9)."""

    sentence_key: SentenceKey
    sentence: str | None
    sentence_type: Literal["AI", "TEMPLATE"]
    template_reason: TemplateReason | None
    generated_at: datetime
    metadata: PipelineMetadata


class LlmCostThresholdReachedEvent(EventEnvelope):
    """측정 사건: 월 LLM 비용이 경보 비율(80%)을 처음 넘음(NFR-X07). 구독자 없이 운영 경보 원천으로만 씀."""

    month: str
    cost_usd: float
    monthly_cap_usd: float
    cost_ratio: float
    alert_threshold_ratio: float


class CoupleProfileChangedEvent(EventEnvelope):
    """[E-1] 회원 → AI. 동의 뒤에만 발행됨."""

    pseudonym_id: str
    consent_status: str
    weaker_fitness_level: str
    age_band: str
    region_code: str | None = None
    consent_version: int
    profile_version: int


class CoupleConsentWithdrawnEvent(EventEnvelope):
    """[E-2] 회원 → AI. couple_id · target_person_id는 받지 않음(가명 번호만)."""

    pseudonym_id: str
    withdrawal_type: str
    consent_version: int


class CourseCandidatePayload(BaseModel):
    """E-3 후보 코스 한 건(코스 서비스 CourseCandidate)."""

    model_config = ConfigDict(extra="ignore")

    course_id: UUID
    distance_km: float | None = None
    standard_walk_minutes: int | None = None
    ascent_level: str | None = None
    stair_level: str | None = None
    shelter_count: int = 0
    average_shelter_interval_minutes: float | None = None
    max_shelter_interval_minutes: int | None = None
    last_checked_date: datetime | str | None = None
    facility_names: list[str] = Field(default_factory=list)

    def to_domain(self) -> CourseCandidate:
        """도메인 후보 값으로 바꿈."""
        checked = self.last_checked_date
        checked_date = None
        if isinstance(checked, datetime):
            checked_date = checked.date()
        elif isinstance(checked, str) and checked:
            checked_date = datetime.fromisoformat(checked[:10]).date()
        return CourseCandidate(
            course_id=str(self.course_id), distance_km=self.distance_km,
            standard_walk_minutes=self.standard_walk_minutes, ascent_level=self.ascent_level,
            stair_level=self.stair_level, shelter_count=self.shelter_count,
            average_shelter_interval_minutes=self.average_shelter_interval_minutes,
            max_shelter_interval_minutes=self.max_shelter_interval_minutes, last_checked_date=checked_date,
            facility_names=list(self.facility_names))


class CourseCandidatesPublishedEvent(EventEnvelope):
    """[E-3] 코스 → AI. 지역 후보 통째 교체."""

    region_code: str
    candidate_version: int
    candidates: list[CourseCandidatePayload]


class WeatherBandChangedEvent(EventEnvelope):
    """[E-4] 코스 → AI."""

    region_code: str
    weather_band: WeatherBand
    season: Season
    base_time: datetime


class OutingFinishedEvent(EventEnvelope):
    """[E-5] 나들이 → AI. couple_id · opened_cheer_count · outing_date는 받지 않음."""

    outing_id: UUID
    pseudonym_id: str
    course_id: UUID
    completed_to_end: bool
    rest_count: int


class CourseLikedEvent(EventEnvelope):
    """[E-6] 나들이 → AI."""

    outing_id: UUID
    pseudonym_id: str
    course_id: UUID


# ───────────────────────── 계층 사이 값 객체 ─────────────────────────
class OutboxChannel(StrEnum):
    """아웃박스 경로(ai-recommend는 SERVICE_EVENT만 사용)."""

    SERVICE_EVENT = "SERVICE_EVENT"
    INNER_EVENT = "INNER_EVENT"
    DELIVERY_JOB = "DELIVERY_JOB"


class OutboxStatus(StrEnum):
    """아웃박스 상태."""

    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


@dataclass
class OutboxRecord:
    """아웃박스 한 행. payload는 공통 머리를 뺀 사건 본문(snake_case JSON)."""

    event_id: UUID
    event_type: str
    schema_version: int
    occurred_at: datetime
    channel: OutboxChannel
    payload: dict[str, object]
    status: OutboxStatus = OutboxStatus.PENDING
    attempt_count: int = 0

    def to_envelope(self) -> EventEnvelope:
        """공통 머리만 담은 봉투를 반환함."""
        return EventEnvelope(event_id=self.event_id, event_type=self.event_type, schema_version=self.schema_version,
                             occurred_at=self.occurred_at)

    def message_body(self) -> dict[str, object]:
        """브로커로 보낼 평평한 본문(공통 머리 + 본문, yaml allOf 모양)."""
        head = self.to_envelope().model_dump(mode="json")
        return {**head, **self.payload}

    @staticmethod
    def from_event(event: EventEnvelope) -> OutboxRecord:
        """발행 사건 DTO를 아웃박스 행으로 바꿈."""
        body = event.model_dump(mode="json")
        payload = {key: value for key, value in body.items()
                   if key not in ("event_id", "event_type", "schema_version", "occurred_at")}
        return OutboxRecord(event_id=event.event_id, event_type=event.event_type,
                            schema_version=event.schema_version, occurred_at=event.occurred_at,
                            channel=OutboxChannel.SERVICE_EVENT, payload=payload)


@dataclass(frozen=True)
class ConfigSnapshot:
    """설정 표 값 묶음(External Configuration Store)."""

    version: int
    values: dict[str, object]
    loaded_at: datetime

    def value(self, key: str) -> object:
        """키 값을 반환함. 예외: 없으면 AiRecommendError(INTERNAL_ERROR, 500)."""
        if key not in self.values:
            raise AiRecommendError("INTERNAL_ERROR", f"설정 키 없음: {key}", 500)
        return self.values[key]

    def float_value(self, key: str) -> float:
        """실수 설정값. 예외: 숫자가 아니면 AiRecommendError(INTERNAL_ERROR, 500)."""
        raw = self.value(key)
        if isinstance(raw, bool) or not isinstance(raw, int | float | str):
            raise AiRecommendError("INTERNAL_ERROR", f"설정 값이 숫자가 아님: {key}", 500)
        return float(raw)

    def int_value(self, key: str) -> int:
        """정수 설정값."""
        return int(self.float_value(key))

    def str_value(self, key: str) -> str:
        """문자열 설정값."""
        return str(self.value(key))

    def list_value(self, key: str) -> list[str]:
        """문자열 목록 설정값. 예외: 목록이 아니면 AiRecommendError(INTERNAL_ERROR, 500)."""
        raw = self.value(key)
        if not isinstance(raw, list):
            raise AiRecommendError("INTERNAL_ERROR", f"설정 값이 목록이 아님: {key}", 500)
        return [str(item) for item in raw]

    def number_map_value(self, key: str) -> dict[str, float]:
        """문자열 → 숫자 사전 설정값. 예외: 사전이 아니면 AiRecommendError(INTERNAL_ERROR, 500)."""
        raw = self.value(key)
        if not isinstance(raw, dict):
            raise AiRecommendError("INTERNAL_ERROR", f"설정 값이 사전이 아님: {key}", 500)
        return {str(name): float(number) for name, number in raw.items()}


class RecomputeJobType(StrEnum):
    """재계산 대기열 작업 종류."""

    COUPLE_RECOMPUTE = "COUPLE_RECOMPUTE"
    SENTENCE_GENERATE = "SENTENCE_GENERATE"


@dataclass(frozen=True)
class RecomputeJob:
    """재계산 작업 한 건. 판 번호를 싣지 않고 꺼낸 시점 입력으로 처리함."""

    job_type: RecomputeJobType
    pseudonym_id: str | None = None
    region_code: str | None = None
    sentence_key: SentenceKey | None = None


@dataclass(frozen=True)
class RecomputeTarget:
    """재계산 대상(부부 · 지역)."""

    pseudonym_id: str
    region_code: str


@dataclass(frozen=True)
class ProfileOrder:
    """늦은 E-1 판정용 저장 판 번호."""

    stored_profile_version: int | None
    withdrawn_consent_version: int | None


@dataclass(frozen=True)
class RankingWeights:
    """순위 가중치(설정 표). weights는 평평한 키 → 값(단계별 한도 'limit.{단계}.{항목}' 포함)."""

    weights: dict[str, float]
    weight_version: str
    comparison_group_ratio: float


@dataclass(frozen=True)
class SentenceSettings:
    """이유 문장 만들기 설정(설정 표에서 읽음, 하드코딩 금지)."""

    forbidden_words: list[str]
    generic_facility_words: list[str]
    monthly_cap_usd: float
    alert_threshold_ratio: float
    max_attempts: int
    retry_base_seconds: float
    max_retry_wait_seconds: float
    prompt_price_per_1k: float
    completion_price_per_1k: float
    prompt_version: str
    embedding_config: str
    max_citation_rewrites: int = 2
    max_llm_calls_per_key: int = 5


@dataclass(frozen=True)
class GenerationResult:
    """LLM 한 번의 결과. 문장이 없으면 sentence=None, missing에 까닭."""

    sentence: str | None
    chunk_id: str | None
    quote: str | None
    missing: str
    model_used: str
    prompt_version: str
    latency_ms: int
    token_usage: TokenUsage


@dataclass(frozen=True)
class SentenceLookup:
    """조합 키 저장 상태."""

    status: SentenceStatus
    stored_fingerprint: str | None = None
    stored_prompt_version: str | None = None

    def reusable(self, current_fingerprint: str) -> bool:
        """같은 지문의 AI 문장이 있으면 다시 만들지 않음(LLM 0회)."""
        return self.status is SentenceStatus.AI_READY and self.stored_fingerprint == current_fingerprint

    def keeps_ai_sentence(self) -> bool:
        """색인 · 임베딩 장애 때 저장 AI 문장을 그대로 둘 수 있는지 반환함."""
        return self.status is SentenceStatus.AI_READY


@dataclass
class IndexSummary:
    """색인 배치 결과 요약."""

    changed: list[str]
    removed: list[str]
    license_skipped: list[str]
    chunk_count: int
    embedded_count: int
    published_generation: str | None
    changed_course_ids: list[str] = field(default_factory=list)
    common_changed: bool = False
    enqueued_jobs: int = 0


@dataclass(frozen=True)
class RetentionPolicy:
    """보관 기간(설정 표, DA-1 · 3 · 4 · 5 가정값)."""

    consent_withdrawal_days: int
    llm_usage_months: int
    outbox_sent_days: int
    outbox_failed_days: int
    processed_event_days: int


@dataclass(frozen=True)
class SharedBreakerState:
    """작업자 차단기 상태 공유 행(llm_breaker_state, 2단계 Redis `ai:breaker:groq` Hash의 MVP DB 대체).

    차단 판단은 작업자 프로세스 안 차단기가 하고(DB 설계 8절), 상태가 바뀔 때 이 행에 남겨 API의 /internal/metrics가
    작업자 상태를 보이게 함. open_until이 지난 OPEN은 읽을 때 HALF_OPEN으로 보임(다음 호출이 시험 호출).
    """

    breaker_key: str
    state: Literal["CLOSED", "OPEN", "HALF_OPEN"]
    failure_count: int
    opened_at: datetime | None
    open_until: datetime | None
    reporter: str
    updated_at: datetime | None = None

    def to_metrics(self, now: datetime) -> CircuitBreakerMetrics:
        """지표 응답 모양으로 바꿈. 차단 시간이 지난 OPEN은 HALF_OPEN."""
        state = self.state
        if state == "OPEN" and self.open_until is not None and now >= self.open_until:
            state = "HALF_OPEN"
        return CircuitBreakerMetrics(state=state, recent_failure_count=self.failure_count, opened_at=self.opened_at)


@dataclass(frozen=True)
class LlmUsageSnapshot:
    """월 LLM 사용량 누적값."""

    month: str
    call_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_avg_ms: int = 0
    latency_p95_ms: int = 0
    request_count: int = 0
    reuse_count: int = 0


@dataclass(frozen=True)
class ServiceClaims:
    """내부 서비스 토큰 확인 결과."""

    subject: str
    scopes: frozenset[str]


class HandleOutcome(StrEnum):
    """사건 · 작업 처리 결과."""

    APPLIED = "APPLIED"
    SKIPPED_DUPLICATE = "SKIPPED_DUPLICATE"
    SKIPPED_STALE = "SKIPPED_STALE"
    SKIPPED_NO_INPUT = "SKIPPED_NO_INPUT"
    REUSED = "REUSED"
