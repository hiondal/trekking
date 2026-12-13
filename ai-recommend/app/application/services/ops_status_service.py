"""운영 상태 확인 흐름(/ready 의존 확인 · /internal/metrics 지표 묶음)."""
from datetime import datetime
from typing import Literal

from app.application import config_keys
from app.application.models import (
    CircuitBreakerMetrics,
    LatencyStats,
    LlmUsageMetrics,
    MetricsResponse,
    ReadinessChecks,
    ReadinessResponse,
    TokenUsage,
)
from app.application.ports import (
    BreakerStatePort,
    ClockPort,
    ConfigPort,
    LanguageModelPort,
    LlmUsagePort,
    RecommendRepositoryPort,
    RecomputeQueuePort,
    SentenceRepositoryPort,
)
from app.domain import llm_call_rules


class OpsStatusService:
    """준비 상태와 운영 지표를 모음. LLM을 호출하지 않고 차단기 값만 읽음.

    /ready는 자기 DB · 재계산 대기열만 봄(LLM 상태는 넣지 않음: LLM이 멈춰도 문장 틀로 정상 동작).
    """

    def __init__(self, recommend_repo: RecommendRepositoryPort, sentence_repo: SentenceRepositoryPort,
                 queue: RecomputeQueuePort, usage: LlmUsagePort, llm: LanguageModelPort, config: ConfigPort,
                 clock: ClockPort, breaker_state: BreakerStatePort | None = None,
                 breaker_key: str = "groq") -> None:
        self.breaker_state = breaker_state
        self.breaker_key = breaker_key
        self.recommend_repo = recommend_repo
        self.sentence_repo = sentence_repo
        self.queue = queue
        self.usage = usage
        self.llm = llm
        self.config = config
        self.clock = clock

    def check_readiness(self) -> ReadinessResponse:
        """DB · 대기열 연결을 확인함. 둘 다 UP일 때만 READY."""
        database: Literal["UP", "DOWN"] = "UP" if self.recommend_repo.ping() else "DOWN"
        queue: Literal["UP", "DOWN"] = "UP" if self.queue.ping() else "DOWN"
        status: Literal["READY", "NOT_READY"] = "READY" if database == "UP" and queue == "UP" else "NOT_READY"
        return ReadinessResponse(status=status, checks=ReadinessChecks(database=database, recompute_queue=queue),
                                 checked_at=self.clock.now())

    def collect_metrics(self) -> MetricsResponse:
        """이번 달 LLM 사용량 · 비용 비율 · 차단기 · 문장 통계 · 대기열 지표를 모음.

        예외: DB · 대기열 실패는 각 포트의 AiRecommendError(503).
        """
        now = self.clock.now()
        month = now.strftime("%Y-%m")
        snap = self.config.get_snapshot([config_keys.MONTHLY_CAP_USD, config_keys.ALERT_THRESHOLD_RATIO])
        cap = snap.float_value(config_keys.MONTHLY_CAP_USD)
        alert = snap.float_value(config_keys.ALERT_THRESHOLD_RATIO)
        usage = self.usage.get_usage(month)
        ratio = llm_call_rules.cost_ratio(usage.cost_usd, cap)
        stats = self.sentence_repo.collect_stats()
        if usage.request_count > 0:
            stats = stats.model_copy(update={"reuse_hit_ratio": usage.reuse_count / usage.request_count})
        llm_usage = LlmUsageMetrics(
            month=month, model_used=self.llm.model_name(), call_count=usage.call_count,
            token_usage=TokenUsage(prompt_tokens=usage.prompt_tokens, completion_tokens=usage.completion_tokens,
                                   total_tokens=usage.prompt_tokens + usage.completion_tokens),
            cost_usd=round(usage.cost_usd, 6), monthly_cap_usd=cap, cost_ratio=round(ratio, 4),
            alert_threshold_ratio=alert, throttled=llm_call_rules.is_throttled(ratio),
            latency_ms=LatencyStats(avg=usage.latency_avg_ms, p95=usage.latency_p95_ms))
        return MetricsResponse(generated_at=now, llm_usage=llm_usage, circuit_breaker=self._circuit_state(now),
                               sentence_stats=stats, recompute_queue=self.queue.get_metrics())

    def _circuit_state(self, now: datetime) -> CircuitBreakerMetrics:
        """작업자가 공유한 차단기 상태(LLM을 부르는 쪽은 작업자). 공유 행이 없으면(한 번도 바뀐 적 없음) 이 프로세스 값."""
        if self.breaker_state is not None:
            shared = self.breaker_state.load(self.breaker_key)
            if shared is not None:
                return shared.to_metrics(now)
        return self.llm.circuit_state()
