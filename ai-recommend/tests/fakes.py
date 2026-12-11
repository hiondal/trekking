"""포트별 가짜 구현(메모리 저장 · 고정 시계 · 가짜 브로커 · 가짜 LLM · 가짜 임베딩). 시험 전용."""
import hashlib
import json
import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from app.application.models import (
    AiRecommendError,
    CircuitBreakerMetrics,
    ConfigSnapshot,
    GenerationResult,
    LanguageModelError,
    LlmUsageSnapshot,
    OutboxChannel,
    OutboxRecord,
    OutboxStatus,
    ProfileOrder,
    QueueMetrics,
    RecomputeJob,
    RecomputeTarget,
    SentenceLookup,
    SentenceStatsMetrics,
    ServiceClaims,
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
    SentenceKey,
    SentenceMaterial,
    WalkRecord,
)
from app.domain.enums import Season, SentenceStatus, SentenceType, TemplateReason, WeatherBand

SEED_FILE = Path(__file__).resolve().parents[1] / "seed" / "config_entries.json"
NOW = datetime(2026, 12, 11, 3, 0, tzinfo=UTC)


def seed_config() -> dict[str, object]:
    """마이그레이션 시드와 같은 설정 값(설명 칸 제외)."""
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return {key: value for key, value in data.items() if not key.startswith("_")}


class FixedClock:
    """고정 시각 + 대기 기록."""

    def __init__(self, now: datetime = NOW) -> None:
        self.current = now
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


class FakeUow:
    """트랜잭션 횟수만 셈(중첩은 바깥에 합류)."""

    def __init__(self) -> None:
        self.depth = 0
        self.commits = 0

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1
            if self.depth == 0:
                self.commits += 1


class FakeConfig:
    """설정 표 가짜(시드 값 + 덮어쓰기)."""

    def __init__(self, **overrides: object) -> None:
        self.values = seed_config()
        self.values.update({key.replace("__", "."): value for key, value in overrides.items()})

    def get_snapshot(self, keys: list[str]) -> ConfigSnapshot:
        missing = [key for key in keys if key not in self.values]
        if missing:
            raise AiRecommendError("INTERNAL_ERROR", f"설정 표에 키 없음: {missing}", 500)
        return ConfigSnapshot(version=1, values={key: self.values[key] for key in keys}, loaded_at=NOW)


class FakeQueue:
    """재계산 대기열 가짜."""

    def __init__(self, up: bool = True, fail: bool = False) -> None:
        self.jobs: list[RecomputeJob] = []
        self.up = up
        self.fail = fail

    def enqueue(self, job: RecomputeJob) -> None:
        if self.fail:
            raise AiRecommendError("QUEUE_UNAVAILABLE", "재계산 대기열에 넣을 수 없음", 503)
        self.jobs.append(job)

    def ping(self) -> bool:
        return self.up

    def get_metrics(self) -> QueueMetrics:
        return QueueMetrics(pending_job_count=len(self.jobs), oldest_job_age_seconds=0, dead_letter_count=0)


class FakeOutbox:
    """아웃박스 가짜."""

    def __init__(self) -> None:
        self.records: list[OutboxRecord] = []

    def append(self, record: OutboxRecord) -> None:
        if all(item.event_id != record.event_id for item in self.records):
            self.records.append(record)

    def fetch_pending(self, channel: OutboxChannel, limit: int) -> list[OutboxRecord]:
        return [item for item in self.records if item.status is OutboxStatus.PENDING and item.channel is channel][:limit]

    def mark_sent(self, event_ids: list[UUID], clear_payload: bool = False) -> None:
        for item in self.records:
            if item.event_id in event_ids:
                item.status = OutboxStatus.SENT
                item.attempt_count += 1

    def mark_failed(self, event_id: UUID, reason: str, give_up: bool) -> None:
        for item in self.records:
            if item.event_id == event_id:
                item.attempt_count += 1
                if give_up:
                    item.status = OutboxStatus.FAILED

    def of_type(self, event_type: str) -> list[OutboxRecord]:
        return [item for item in self.records if item.event_type == event_type]


class FakeProcessed:
    """처리한 사건 번호 가짜."""

    def __init__(self) -> None:
        self.ids: dict[UUID, str] = {}

    def is_processed(self, event_id: UUID) -> bool:
        return event_id in self.ids

    def mark_processed(self, event_id: UUID, event_type: str) -> None:
        self.ids.setdefault(event_id, event_type)


def candidate(course_id: str, **values: Any) -> CourseCandidate:
    """후보 코스 견본(값을 바꿔 쓸 수 있음)."""
    base = CourseCandidate(course_id=course_id, distance_km=3.2, standard_walk_minutes=90, ascent_level="LOW",
                           stair_level="LOW", shelter_count=4, average_shelter_interval_minutes=15.0,
                           max_shelter_interval_minutes=22, last_checked_date=date(2026, 11, 28),
                           facility_names=["솔샘 쉼터", "흰구름 쉼터 화장실"])
    return replace(base, **values)


@dataclass
class FakeRecommendRepo:
    """부부 입력 · 후보 · 날씨 · 이력 · 결과를 메모리에 둠."""

    couples: dict[str, CoupleInput] = field(default_factory=dict)
    withdrawn: dict[str, int] = field(default_factory=dict)
    candidates: dict[str, list[CourseCandidate]] = field(default_factory=dict)
    candidate_versions: dict[str, int] = field(default_factory=dict)
    weather: dict[str, tuple[WeatherBand, Season, datetime]] = field(default_factory=dict)
    walks: dict[str, WalkRecord] = field(default_factory=dict)
    results: dict[tuple[str, str], Recommendation] = field(default_factory=dict)
    groups: dict[str, bool] = field(default_factory=dict)
    up: bool = True
    delete_before_save: bool = False

    def find_profile_order(self, pseudonym_id: str) -> ProfileOrder:
        couple = self.couples.get(pseudonym_id)
        return ProfileOrder(couple.profile_version if couple else None, self.withdrawn.get(pseudonym_id))

    def save_couple_input(self, couple: CoupleInput) -> None:
        old = self.couples.get(couple.pseudonym_id)
        self.couples[couple.pseudonym_id] = replace(couple, history_version=old.history_version if old else 0)

    def list_candidate_regions(self) -> list[str]:
        return sorted(self.candidates)

    def get_candidate_version(self, region_code: str) -> int | None:
        return self.candidate_versions.get(region_code)

    def replace_candidates(self, region_code: str, candidates: list[CourseCandidate], candidate_version: int) -> None:
        self.candidates[region_code] = list(candidates)
        self.candidate_versions[region_code] = candidate_version

    def save_weather_band(self, region_code: str, weather_band: WeatherBand, season: Season,
                          base_time: datetime) -> bool:
        current = self.weather.get(region_code)
        if current is not None and current[2] >= base_time:
            return False
        self.weather[region_code] = (weather_band, season, base_time)
        return True

    def record_walk(self, record: WalkRecord) -> bool:
        couple = self.couples.get(record.pseudonym_id)
        if couple is None:
            return False
        key = f"{record.outing_id}:{'like' if record.liked else 'finish'}"
        if key not in self.walks:
            self.walks[key] = record
            self.couples[record.pseudonym_id] = replace(couple, history_version=couple.history_version + 1)
        return True

    def list_recompute_targets(self, region_code: str | None, pseudonym_id: str | None) -> list[RecomputeTarget]:
        targets = []
        for couple in self.couples.values():
            if pseudonym_id and couple.pseudonym_id != pseudonym_id:
                continue
            region = region_code or couple.region_code
            if region and region in self.candidates and (region_code is None or couple.region_code == region_code
                                                          or pseudonym_id):
                targets.append(RecomputeTarget(couple.pseudonym_id, region))
        return targets

    def load_ranking_input(self, pseudonym_id: str, region_code: str) -> RankingInput | None:
        couple = self.couples.get(pseudonym_id)
        if couple is None:
            return None
        band, season, at = self.weather.get(region_code, (WeatherBand.MILD, Season.WINTER, NOW))
        history = [walk for walk in self.walks.values() if walk.pseudonym_id == pseudonym_id]
        version = InputVersion(couple.profile_version, self.candidate_versions.get(region_code, 0), at,
                               couple.history_version)
        return RankingInput(couple=couple, region_code=region_code, candidates=self.candidates.get(region_code, []),
                            weather_band=band, season=season, history=history, input_version=version)

    def exists_result(self, pseudonym_id: str, region_code: str, input_version: InputVersion) -> bool:
        found = self.results.get((pseudonym_id, region_code))
        return found is not None and found.input_version == input_version

    def get_or_assign_comparison_group(self, pseudonym_id: str, ratio: float) -> bool:
        from app.domain.recommend_rules import assign_comparison_group

        return self.groups.setdefault(pseudonym_id, assign_comparison_group(pseudonym_id, ratio))

    def save_result(self, recommendation: Recommendation) -> bool:
        if self.delete_before_save:
            self.couples.pop(recommendation.pseudonym_id, None)
        if recommendation.pseudonym_id not in self.couples:
            return False
        self.results[(recommendation.pseudonym_id, recommendation.region_code)] = recommendation
        return True

    def delete_couple_data(self, pseudonym_id: str, withdrawn_consent_version: int) -> int:
        removed = 1 if self.couples.pop(pseudonym_id, None) else 0
        self.walks = {key: walk for key, walk in self.walks.items() if walk.pseudonym_id != pseudonym_id}
        self.results = {key: value for key, value in self.results.items() if key[0] != pseudonym_id}
        self.groups.pop(pseudonym_id, None)
        self.withdrawn[pseudonym_id] = withdrawn_consent_version
        return removed

    def delete_walk_history(self, pseudonym_id: str) -> int:
        before = len(self.walks)
        self.walks = {key: walk for key, walk in self.walks.items() if walk.pseudonym_id != pseudonym_id}
        couple = self.couples.get(pseudonym_id)
        if couple:
            self.couples[pseudonym_id] = replace(couple, history_version=couple.history_version + 1)
        return before - len(self.walks)

    def ping(self) -> bool:
        return self.up


@dataclass
class FakeSentenceRepo:
    """이유 문장 · 코스 재료 메모리 저장."""

    rows: dict[SentenceKey, ReasonSentence] = field(default_factory=dict)
    courses: dict[str, CourseCandidate] = field(default_factory=dict)
    regions: dict[str, list[str]] = field(default_factory=dict)

    def get_status(self, key: SentenceKey) -> SentenceLookup:
        row = self.rows.get(key)
        if row is None:
            return SentenceLookup(SentenceStatus.MISSING)
        status = SentenceStatus.AI_READY if row.sentence_type is SentenceType.AI else SentenceStatus.TEMPLATE_MARKED
        return SentenceLookup(status, row.input_fingerprint, row.prompt_version)

    def find_keys_to_regenerate(self, region_code: str) -> list[SentenceKey]:
        return []

    def find_missing_keys(self, region_code: str, weather_band: WeatherBand, season: Season) -> list[SentenceKey]:
        keys = [SentenceKey(course_id, weather_band, stage, season)
                for course_id in self.regions.get(region_code, []) for stage in (1, 2, 3)]
        return [key for key in keys if key not in self.rows]

    def load_course_material(self, course_id: str) -> CourseCandidate | None:
        return self.courses.get(course_id)

    def save(self, sentence: ReasonSentence) -> None:
        self.rows[sentence.sentence_key] = sentence

    def list_retry_keys(self, reasons: frozenset[TemplateReason]) -> list[SentenceKey]:
        return [key for key, row in self.rows.items() if row.template_reason in reasons]

    def find_keys_for_rag_refresh(self, course_ids: list[str], include_all: bool) -> list[SentenceKey]:
        return [key for key in self.rows if include_all or key.course_id in course_ids]

    def collect_stats(self) -> SentenceStatsMetrics:
        rows = list(self.rows.values())
        ai = sum(1 for row in rows if row.sentence_type is SentenceType.AI)
        reasons: dict[str, int] = {}
        for row in rows:
            if row.template_reason:
                reasons[row.template_reason.value] = reasons.get(row.template_reason.value, 0) + 1
        return SentenceStatsMetrics(total_count=len(rows), ai_count=ai, template_count=len(rows) - ai,
                                    fallback_ratio=(len(rows) - ai) / len(rows) if rows else 0.0,
                                    template_reason_counts=reasons)


class FakeUsage:
    """월 사용량 가짜."""

    def __init__(self, cost_usd: float = 0.0) -> None:
        self.snapshot = LlmUsageSnapshot(month="2026-12", cost_usd=cost_usd)
        self.calls = 0

    def get_usage(self, month: str) -> LlmUsageSnapshot:
        return self.snapshot

    def add_call(self, month: str, token_usage: TokenUsage | None, cost_usd: float, latency_ms: int,
                 call_count: int) -> LlmUsageSnapshot:
        self.calls += call_count
        tokens = token_usage or TokenUsage(prompt_tokens=0, completion_tokens=0, total_tokens=0)
        self.snapshot = replace(self.snapshot, call_count=self.snapshot.call_count + call_count,
                                prompt_tokens=self.snapshot.prompt_tokens + tokens.prompt_tokens,
                                completion_tokens=self.snapshot.completion_tokens + tokens.completion_tokens,
                                cost_usd=self.snapshot.cost_usd + cost_usd)
        return self.snapshot

    def record_request(self, month: str, reused: bool) -> None:
        self.snapshot = replace(self.snapshot, request_count=self.snapshot.request_count + 1,
                                reuse_count=self.snapshot.reuse_count + (1 if reused else 0))


def chunk(chunk_id: str, text: str, scope_key: str = "c-1", **metadata: Any) -> RetrievedChunk:
    """근거 청크 견본."""
    meta = {"scope_key": scope_key, "access_level": "public", "attribution": "가상 출처",
            "collected_at": "2026-12-11", "text_hash": hashlib.sha256(text.encode()).hexdigest(), **metadata}
    return RetrievedChunk(chunk_id=chunk_id, text=text, metadata=meta, score=1.0, rag_generation="g-test")


class FakeRetriever:
    """고정 근거(또는 오류)를 돌려줌."""

    def __init__(self, chunks: list[RetrievedChunk] | None = None, error: AiRecommendError | None = None) -> None:
        self.chunks = chunks or []
        self.error = error
        self.queries: list[RagQuery] = []

    def retrieve(self, query: RagQuery) -> list[RetrievedChunk]:
        self.queries.append(query)
        if self.error:
            raise self.error
        return list(self.chunks)

    def active_generation(self) -> str | None:
        return "g-test"


def generation(sentence: str | None, chunk_id: str | None = None, quote: str | None = None,
               prompt_tokens: int = 3000, completion_tokens: int = 300) -> GenerationResult:
    """LLM 결과 견본."""
    return GenerationResult(sentence=sentence, chunk_id=chunk_id, quote=quote, missing="" if sentence else "근거 없음",
                            model_used="groq/openai/gpt-oss-20b", prompt_version="reason-rag-v1", latency_ms=500,
                            token_usage=TokenUsage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                                                   total_tokens=prompt_tokens + completion_tokens))


class FakeLlm:
    """정해 둔 순서대로 결과 · 오류를 돌려주고 받은 인자를 남김."""

    def __init__(self, script: list[GenerationResult | LanguageModelError] | None = None) -> None:
        self.script = list(script or [])
        self.calls: list[dict[str, Any]] = []

    def generate_reason(self, material: SentenceMaterial, evidence: list[RetrievedChunk], feedback: str,
                        prompt_version: str) -> GenerationResult:
        self.calls.append({"material": material, "evidence": evidence, "feedback": feedback})
        step = self.script.pop(0) if self.script else generation(None)
        if isinstance(step, LanguageModelError):
            raise step
        return step

    def circuit_state(self) -> CircuitBreakerMetrics:
        return CircuitBreakerMetrics(state="CLOSED", recent_failure_count=0)

    def model_name(self) -> str:
        return "groq/openai/gpt-oss-20b"


class FakeVerifier:
    """'Bearer ok-{scope}' 꼴 토큰만 통과."""

    def verify(self, authorization: str | None, required_scope: str) -> ServiceClaims:
        if not authorization or not authorization.startswith("Bearer "):
            raise AiRecommendError("UNAUTHORIZED", "서비스 토큰이 없음", 401)
        scopes = frozenset(authorization.removeprefix("Bearer ok-").split(","))
        if required_scope not in scopes:
            raise AiRecommendError("FORBIDDEN", f"권한 범위 없음: {required_scope}", 403)
        return ServiceClaims(subject="ops-tool", scopes=scopes)


class FakeEmbeddings:
    """글자 2-그램 해시로 만든 결정적 벡터(같은 글이면 같은 벡터, 겹치는 낱말이 많을수록 가까움)."""

    def __init__(self, dimension: int = 64, fail_after: int | None = None) -> None:
        self.model = "fake-embedding"
        self.dimension = dimension
        self.fail_after = fail_after
        self.embedded_texts: list[str] = []

    def config_key(self) -> str:
        return f"fake/{self.model}/{self.dimension}"

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        compact = "".join(text.split())
        for index in range(len(compact) - 1):
            bucket = int(hashlib.md5(compact[index:index + 2].encode()).hexdigest(), 16) % self.dimension
            vector[bucket] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        from app.infrastructure.rag_embeddings import EmbeddingError

        if self.fail_after is not None and len(self.embedded_texts) + len(texts) > self.fail_after:
            raise EmbeddingError("가짜 임베딩 실패")
        self.embedded_texts.extend(texts)
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
