"""이유 문장 만들기 흐름(RAG 근거 → LLM 생성 · 재시도 · 인용 재작성 → 출력 검사 → 저장 + E-9) · 밤 재시도."""
import logging
import random
import time
from dataclasses import dataclass
from typing import Literal

from app.application import config_keys
from app.application.models import (
    AiRecommendError,
    GenerationResult,
    HandleOutcome,
    LanguageModelError,
    LlmCostThresholdReachedEvent,
    LlmErrorKind,
    OutboxRecord,
    PipelineMetadata,
    ReasonSentencePublishedEvent,
    RecomputeJob,
    RecomputeJobType,
    SentenceSettings,
    TokenUsage,
    new_envelope_fields,
)
from app.application.ports import (
    ClockPort,
    ConfigPort,
    LanguageModelPort,
    LlmUsagePort,
    OutboxPort,
    RecomputeQueuePort,
    RetrieverPort,
    SentenceRepositoryPort,
    UnitOfWorkPort,
)
from app.domain import llm_call_rules, rag_rules, sentence_rules
from app.domain.entities import CourseCandidate, ReasonSentence, RetrievedChunk, SentenceKey, SentenceMaterial
from app.domain.enums import SentenceType, TemplateReason
from app.domain.sentence_rules import FactViolation

logger = logging.getLogger(__name__)


@dataclass
class _CallBudget:
    """조합 키 하나에 쓴 LLM 호출 수 · 토큰 · 시간 누계(키당 상한 5회, 재시도 + 재작성 합계)."""

    limit: int
    calls: int = 0
    last_attempts: int = 0
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def exhausted(self) -> bool:
        return self.calls >= self.limit

    def token_usage(self) -> TokenUsage | None:
        if self.calls == 0:
            return None
        return TokenUsage(prompt_tokens=self.prompt_tokens, completion_tokens=self.completion_tokens,
                          total_tokens=self.prompt_tokens + self.completion_tokens)


class _TemplateOutcome(Exception):
    """생성 단계가 문장 틀 사유로 끝났음을 알리는 내부 신호."""

    def __init__(self, reason: TemplateReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


class ReasonSentenceService:
    """조합 키 단위로 근거 있는 이유 문장을 만들고, 실패하면 문장 틀 사유를 남김.

    LLM · 검색 · 저장은 주입받은 포트에 맡기며, 메인 화면 경로에서는 부르지 않음(작업자 전용).
    embedding_config는 입력 지문 재료(임베딩 모델 · 차원)로, bootstrap이 임베딩 어댑터 값으로 넣음.
    """

    def __init__(self, sentence_repo: SentenceRepositoryPort, retriever: RetrieverPort, llm: LanguageModelPort,
                 usage: LlmUsagePort, config: ConfigPort, outbox: OutboxPort, queue: RecomputeQueuePort,
                 uow: UnitOfWorkPort, clock: ClockPort, embedding_config: str) -> None:
        self.sentence_repo = sentence_repo
        self.retriever = retriever
        self.llm = llm
        self.usage = usage
        self.config = config
        self.outbox = outbox
        self.queue = queue
        self.uow = uow
        self.clock = clock
        self.embedding_config = embedding_config

    def generate(self, job: RecomputeJob) -> HandleOutcome:
        """조합 키 1개의 이유 문장을 만듦.

        분기(LLM을 부르지 않는 경우 먼저): 코스 재료 없음 → SKIPPED_NO_INPUT, 근거 검색 실패 → 저장 AI 문장 유지
        또는 GENERATION_FAILED 틀, 지문 같은 AI 문장 → REUSED, 월 비용 100% → COST_LIMIT 틀, 코스 · 길 근거 0건
        (공통 안내만 · 0건) → NO_EVIDENCE 틀. 그 밖에는 근거를 코스 우선으로 줄 세워 LLM 생성 · 인용 검증(글자 대조 +
        코스 근거 인용) → 출력 검사 4종 → 사실 대조(위반 시 재작성 1회) → 저장 + E-9.
        예외: 작업 칸이 비면 ValueError(처리 실패 → 재전달).
        """
        if job.job_type is not RecomputeJobType.SENTENCE_GENERATE or job.sentence_key is None:
            raise ValueError("SENTENCE_GENERATE 작업에는 sentence_key가 필요함")
        key = job.sentence_key
        settings = self._load_settings()
        lookup = self.sentence_repo.get_status(key)
        course = self.sentence_repo.load_course_material(key.course_id)
        if course is None:
            return HandleOutcome.SKIPPED_NO_INPUT
        material = sentence_rules.select_material(course, key.weather_band, key.season, key.stage)
        month = self.clock.now().strftime("%Y-%m")

        try:
            evidence = self._find_evidence(material, key)
        except AiRecommendError as error:
            logger.warning("근거 검색 실패 key=%s code=%s", key, error.code)
            if lookup.keeps_ai_sentence():
                return HandleOutcome.REUSED
            empty_fp = sentence_rules.fingerprint(course, settings.prompt_version,
                                                  rag_rules.evidence_fingerprint([]), self.embedding_config)
            self._save_template(key, TemplateReason.GENERATION_FAILED, empty_fp, None, settings)
            return HandleOutcome.APPLIED

        evidence_fp = rag_rules.evidence_fingerprint(evidence)
        current_fp = sentence_rules.fingerprint(course, settings.prompt_version, evidence_fp, self.embedding_config)
        if lookup.reusable(current_fp):
            with self.uow.transaction():
                self.usage.record_request(month, reused=True)
            return HandleOutcome.REUSED
        with self.uow.transaction():
            self.usage.record_request(month, reused=False)

        snapshot = self.usage.get_usage(month)
        if llm_call_rules.is_throttled(llm_call_rules.cost_ratio(snapshot.cost_usd, settings.monthly_cap_usd)):
            self._save_template(key, TemplateReason.COST_LIMIT, current_fp, None, settings)
            return HandleOutcome.APPLIED
        if not any(rag_rules.is_course_scoped(chunk) for chunk in evidence):
            # 코스 · 길 근거 0건(공통 안내만)이면 '그 코스'의 이유를 댈 수 없음 → LLM 없이 틀(6.3 범위 밖 기대 결과)
            self._save_template(key, TemplateReason.NO_EVIDENCE, current_fp, None, settings)
            return HandleOutcome.APPLIED

        budget = _CallBudget(limit=settings.max_llm_calls_per_key)
        ordered = rag_rules.prioritize_evidence(evidence)
        model_used: str | None = None
        try:
            result = self._generate_grounded(material, ordered, settings, budget, month)
            model_used = result.model_used
            sentence, failure = self._check_output(result, material, course, settings)
            if isinstance(failure, list):
                # 사실 대조 위반: 위반 내용을 피드백으로 1회만 다시 씀(키당 호출 상한 안). 그래도 어긋나면 틀
                if budget.exhausted():
                    raise _TemplateOutcome(sentence_rules.fact_reason(failure))
                logger.info("사실 대조 위반 → 재작성 key=%s codes=%s", key, [item.code for item in failure])
                result = self._generate_grounded(material, ordered, settings, budget, month,
                                                 first_feedback=sentence_rules.fact_feedback(failure), rounds=1)
                model_used = result.model_used
                sentence, failure = self._check_output(result, material, course, settings)
                if isinstance(failure, list):
                    raise _TemplateOutcome(sentence_rules.fact_reason(failure))
            if failure is not None:
                raise _TemplateOutcome(failure)
        except _TemplateOutcome as outcome:
            # 버린 문장 본문은 저장 · 기록하지 않음(사유만, NFR-COMM-080a)
            logger.info("문장 틀 key=%s reason=%s", key, outcome.reason.value)
            self._save_template(key, outcome.reason, current_fp, budget, settings, model_used=model_used)
            return HandleOutcome.APPLIED

        cited = next(chunk for chunk in evidence if chunk.chunk_id == result.chunk_id)
        reason = ReasonSentence(
            sentence_key=key, sentence=sentence, sentence_type=SentenceType.AI, template_reason=None,
            input_fingerprint=current_fp, generated_at=self.clock.now(), evidence_chunk_id=cited.chunk_id,
            evidence_quote=(result.quote or "").strip(), evidence_source=cited.source_label(),
            evidence_fingerprint=evidence_fp, rag_generation=cited.rag_generation or None,
            prompt_version=settings.prompt_version)
        metadata = PipelineMetadata(source="LLM", model_used=result.model_used, prompt_version=settings.prompt_version,
                                    latency_ms=budget.latency_ms, attempt_count=min(budget.last_attempts, 3),
                                    token_usage=budget.token_usage())
        with self.uow.transaction():
            self.sentence_repo.save(reason)
            self.outbox.append(OutboxRecord.from_event(self._published_event(reason, metadata)))
        return HandleOutcome.APPLIED

    def enqueue_nightly_retries(self) -> int:
        """일시 장애 · 비용 한도로 틀이 된 조합 키를 다시 문장 작업으로 넣음(밤 작업). 반환값: 넣은 수."""
        keys = self.sentence_repo.list_retry_keys(sentence_rules.NIGHTLY_RETRY_REASONS)
        for key in keys:
            self.queue.enqueue(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
        return len(keys)

    def _load_settings(self) -> SentenceSettings:
        """설정 표에서 문장 만들기 설정을 읽음."""
        snap = self.config.get_snapshot(config_keys.SENTENCE_KEYS)
        return SentenceSettings(
            forbidden_words=snap.list_value(config_keys.FORBIDDEN_WORDS),
            generic_facility_words=snap.list_value(config_keys.GENERIC_FACILITY_WORDS),
            monthly_cap_usd=snap.float_value(config_keys.MONTHLY_CAP_USD),
            alert_threshold_ratio=snap.float_value(config_keys.ALERT_THRESHOLD_RATIO),
            max_attempts=snap.int_value(config_keys.MAX_ATTEMPTS),
            retry_base_seconds=snap.float_value(config_keys.RETRY_BASE_SECONDS),
            max_retry_wait_seconds=snap.float_value(config_keys.MAX_RETRY_WAIT_SECONDS),
            prompt_price_per_1k=snap.float_value(config_keys.PROMPT_PRICE_PER_1K),
            completion_price_per_1k=snap.float_value(config_keys.COMPLETION_PRICE_PER_1K),
            prompt_version=snap.str_value(config_keys.PROMPT_VERSION),
            embedding_config=self.embedding_config,
            max_citation_rewrites=snap.int_value(config_keys.MAX_CITATION_REWRITES),
            max_llm_calls_per_key=snap.int_value(config_keys.MAX_LLM_CALLS_PER_KEY))

    def _find_evidence(self, material: SentenceMaterial, key: SentenceKey) -> list[RetrievedChunk]:
        """조합 키 재료로 조회문을 만들어 그 코스 범위의 근거를 찾음(역할 · 코스 번호는 서버 값)."""
        return self.retriever.retrieve(rag_rules.build_query(material, key.course_id))

    def _check_output(self, result: GenerationResult, material: SentenceMaterial, course: CourseCandidate,
                      settings: SentenceSettings) -> tuple[str, TemplateReason | list[FactViolation] | None]:
        """출력 검사 4종(길이 · 숫자 · 금칙어 · 시설 이름) → 사실 대조 순서로 봄.

        반환값: (문장, 실패). 실패가 None이면 통과, TemplateReason이면 4종 탈락(재작성 없음, 4.2 표),
        FactViolation 목록이면 사실 대조 위반(재작성 1회 대상).
        """
        sentence = (result.sentence or "").strip()
        check = sentence_rules.check_sentence(sentence, material, course.facility_names, settings.forbidden_words,
                                              settings.generic_facility_words)
        if not check.passed and check.reason is not None:
            return sentence, check.reason
        violations = sentence_rules.check_facts(sentence, course)
        return sentence, (violations or None)

    def _generate_grounded(self, material: SentenceMaterial, evidence: list[RetrievedChunk],
                           settings: SentenceSettings, budget: _CallBudget, month: str, first_feedback: str = "",
                           rounds: int | None = None) -> GenerationResult:
        """LLM 생성 + 인용 검증 재작성(최대 max_citation_rewrites회, 키당 호출 상한 안).

        인용 검증 = 글자 그대로 대조(rag_rules.verify_citation) + 코스 근거 인용 규칙(verify_course_citation).
        first_feedback은 사실 대조 재작성 때 첫 호출에 넣는 피드백, rounds는 이번 호출 횟수 상한(없으면 설정값 + 1).
        예외: _TemplateOutcome(NO_EVIDENCE · CITATION_FAILED · CIRCUIT_OPEN · GENERATION_FAILED).
        """
        evidence_text = {chunk.chunk_id: chunk.text for chunk in evidence}
        feedback = first_feedback
        for _round in range(rounds if rounds is not None else settings.max_citation_rewrites + 1):
            if budget.exhausted():
                break
            try:
                result = self._call_with_retry(material, evidence, feedback, settings, budget, month)
            except LanguageModelError as error:
                if error.kind is LlmErrorKind.INVALID_OUTPUT:
                    feedback = "응답이 지정한 JSON 형식이 아니거나 문장이 2개 이상임"
                    continue
                if error.kind is LlmErrorKind.CIRCUIT_OPEN:
                    raise _TemplateOutcome(TemplateReason.CIRCUIT_OPEN) from error
                raise _TemplateOutcome(TemplateReason.GENERATION_FAILED) from error
            if result.sentence is None or not result.sentence.strip():
                raise _TemplateOutcome(TemplateReason.NO_EVIDENCE)
            failures = (rag_rules.verify_citation(result.chunk_id or "", result.quote or "", evidence_text)
                        or rag_rules.verify_course_citation(result.chunk_id or "", evidence))
            if not failures:
                return result
            feedback = "; ".join(failures)
        raise _TemplateOutcome(TemplateReason.CITATION_FAILED)

    def _call_with_retry(self, material: SentenceMaterial, evidence: list[RetrievedChunk], feedback: str,
                         settings: SentenceSettings, budget: _CallBudget, month: str) -> GenerationResult:
        """일시 실패만 지수 대기 + 흔들림으로 재시도함(총 max_attempts회, 키당 상한 안).

        429의 retry-after가 최대 대기보다 길면 기다리지 않고 실패로 끝냄(FL-19).
        """
        attempt = 0
        while True:
            attempt += 1
            budget.last_attempts = attempt
            try:
                result = self.llm.generate_reason(material, evidence, feedback, settings.prompt_version)
            except LanguageModelError as error:
                if error.called():
                    self._record_usage(month, error.token_usage, error.latency_ms, budget, settings)
                last_try = attempt >= settings.max_attempts or budget.exhausted()
                if not error.retryable() or last_try:
                    raise
                if not llm_call_rules.should_wait(error.retry_after_seconds, settings.max_retry_wait_seconds):
                    raise
                started = time.perf_counter()
                self.clock.sleep(llm_call_rules.backoff_seconds(
                    attempt, settings.retry_base_seconds, random.random(), error.retry_after_seconds))
                budget.latency_ms += int((time.perf_counter() - started) * 1000)
                continue
            self._record_usage(month, result.token_usage, result.latency_ms, budget, settings)
            return result

    def _record_usage(self, month: str, token_usage: TokenUsage | None, latency_ms: int, budget: _CallBudget,
                      settings: SentenceSettings) -> None:
        """호출 1회 사용량 · 비용을 누적하고, 이번 호출로 경보 비율을 처음 넘으면 측정 사건을 남김."""
        budget.calls += 1
        budget.latency_ms += latency_ms
        prompt_tokens = token_usage.prompt_tokens if token_usage else 0
        completion_tokens = token_usage.completion_tokens if token_usage else 0
        budget.prompt_tokens += prompt_tokens
        budget.completion_tokens += completion_tokens
        cost = llm_call_rules.estimate_cost_usd(prompt_tokens, completion_tokens, settings.prompt_price_per_1k,
                                                settings.completion_price_per_1k)
        with self.uow.transaction():
            before = self.usage.get_usage(month)
            after = self.usage.add_call(month, token_usage, cost, latency_ms, 1)
            previous_ratio = llm_call_rules.cost_ratio(before.cost_usd, settings.monthly_cap_usd)
            new_ratio = llm_call_rules.cost_ratio(after.cost_usd, settings.monthly_cap_usd)
            if llm_call_rules.crossed_alert_threshold(previous_ratio, new_ratio, settings.alert_threshold_ratio):
                logger.warning("LLM 월 비용 경보 비율 도달 month=%s ratio=%.3f", month, new_ratio)
                alert = LlmCostThresholdReachedEvent(
                    **new_envelope_fields("LlmCostThresholdReached", self.clock.now()), month=month,
                    cost_usd=after.cost_usd, monthly_cap_usd=settings.monthly_cap_usd, cost_ratio=new_ratio,
                    alert_threshold_ratio=settings.alert_threshold_ratio)
                self.outbox.append(OutboxRecord.from_event(alert))

    def _save_template(self, key: SentenceKey, reason: TemplateReason, fingerprint: str, budget: _CallBudget | None,
                       settings: SentenceSettings, model_used: str | None = None) -> None:
        """문장 틀 표시를 저장하고 E-9(TEMPLATE)를 같은 트랜잭션으로 남김."""
        sentence = self._template(key, reason, fingerprint)
        sentence.prompt_version = settings.prompt_version
        called = budget is not None and budget.calls > 0
        metadata = PipelineMetadata(
            source="TEMPLATE", model_used=(model_used or self.llm.model_name()) if called else None,
            prompt_version=settings.prompt_version if called else None,
            latency_ms=budget.latency_ms if budget else 0,
            attempt_count=min(budget.last_attempts, 3) if called and budget else 0,
            token_usage=budget.token_usage() if budget else None)
        with self.uow.transaction():
            self.sentence_repo.save(sentence)
            self.outbox.append(OutboxRecord.from_event(self._published_event(sentence, metadata)))

    def _template(self, key: SentenceKey, reason: TemplateReason, fingerprint: str) -> ReasonSentence:
        """문장 틀 표시 값(문장 본문 없음)."""
        return ReasonSentence(sentence_key=key, sentence=None, sentence_type=SentenceType.TEMPLATE,
                              template_reason=reason, input_fingerprint=fingerprint, generated_at=self.clock.now())

    def _published_event(self, sentence: ReasonSentence, metadata: PipelineMetadata) -> ReasonSentencePublishedEvent:
        """E-9 사건 본문(근거 · 인용문은 싣지 않음, R-9)."""
        sentence_type: Literal["AI", "TEMPLATE"] = "AI" if sentence.sentence_type is SentenceType.AI else "TEMPLATE"
        return ReasonSentencePublishedEvent(
            **new_envelope_fields("ReasonSentencePublished", self.clock.now()), sentence_key=sentence.sentence_key,
            sentence=sentence.sentence, sentence_type=sentence_type, template_reason=sentence.template_reason,
            generated_at=sentence.generated_at, metadata=metadata)
