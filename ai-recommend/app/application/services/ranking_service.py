"""부부 추천 순위 계산 흐름(COUPLE_RECOMPUTE 작업 → 결과 저장 + E-7 → 문장 없는 키 작업)."""
import time

from app.application import config_keys
from app.application.models import (
    HandleOutcome,
    OutboxRecord,
    PipelineMetadata,
    RankingWeights,
    RecommendationComputedEvent,
    RecomputeJob,
    RecomputeJobType,
    new_envelope_fields,
)
from app.application.ports import (
    ClockPort,
    ConfigPort,
    OutboxPort,
    RankingPort,
    RecommendRepositoryPort,
    RecomputeQueuePort,
    SentenceRepositoryPort,
    UnitOfWorkPort,
)
from app.domain import recommend_rules
from app.domain.entities import RankedCourse, RankingInput, Recommendation, ScoredCourse, SentenceKey
from app.domain.enums import SentenceStatus


class RankingService:
    """순위는 RankingPort(규칙 점수)에 맡기고 비교 묶음 · 문장 종류 · 저장 · 발행만 조율함. LLM을 부르지 않음."""

    def __init__(self, recommend_repo: RecommendRepositoryPort, sentence_repo: SentenceRepositoryPort,
                 ranking: RankingPort, config: ConfigPort, queue: RecomputeQueuePort, outbox: OutboxPort,
                 uow: UnitOfWorkPort, clock: ClockPort) -> None:
        self.recommend_repo = recommend_repo
        self.sentence_repo = sentence_repo
        self.ranking = ranking
        self.config = config
        self.queue = queue
        self.outbox = outbox
        self.uow = uow
        self.clock = clock

    def compute(self, job: RecomputeJob) -> HandleOutcome:
        """부부 · 지역 순위를 다시 계산함.

        방법: 현재 입력 읽기(없으면 SKIPPED_NO_INPUT) → 같은 입력 판 결과 있으면 SKIPPED_DUPLICATE →
        가중치 → 순위 → 비교 묶음 · 문장 키/종류 → 결과 교체 + E-7(한 트랜잭션) → 문장 없는 키만 작업 넣기.
        예외: 작업 칸이 비면 ValueError(처리 실패 → 재전달).
        """
        if job.job_type is not RecomputeJobType.COUPLE_RECOMPUTE or not job.pseudonym_id or not job.region_code:
            raise ValueError("COUPLE_RECOMPUTE 작업에는 pseudonym_id · region_code가 필요함")
        ranking_input = self.recommend_repo.load_ranking_input(job.pseudonym_id, job.region_code)
        if ranking_input is None:
            return HandleOutcome.SKIPPED_NO_INPUT
        if self.recommend_repo.exists_result(job.pseudonym_id, job.region_code, ranking_input.input_version):
            return HandleOutcome.SKIPPED_DUPLICATE
        weights = self._load_weights()
        started = time.perf_counter()
        scored = self.ranking.rank(ranking_input, weights)
        latency_ms = int((time.perf_counter() - started) * 1000)
        with self.uow.transaction():
            in_group = self.recommend_repo.get_or_assign_comparison_group(job.pseudonym_id,
                                                                          weights.comparison_group_ratio)
            rankings, missing_keys = self._attach_sentences(scored, ranking_input, in_group)
            recommendation = Recommendation(
                pseudonym_id=job.pseudonym_id, region_code=job.region_code, rankings=rankings,
                computed_at=self.clock.now(), input_version=ranking_input.input_version,
                weight_version=weights.weight_version)
            saved = self.recommend_repo.save_result(recommendation)
            if saved:
                metadata = PipelineMetadata(source="RULE_SCORE", model_used=self.ranking.model_name(),
                                            latency_ms=latency_ms, attempt_count=0)
                self.outbox.append(OutboxRecord.from_event(self._computed_event(recommendation, metadata)))
        if not saved:
            return HandleOutcome.SKIPPED_NO_INPUT
        for key in missing_keys:
            self.queue.enqueue(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
        return HandleOutcome.APPLIED

    def _load_weights(self) -> RankingWeights:
        """설정 표의 가중치 · 판 · 비교 묶음 비율을 읽음."""
        snapshot = self.config.get_snapshot(config_keys.RANKING_KEYS)
        return RankingWeights(weights=snapshot.number_map_value(config_keys.RANKING_WEIGHTS),
                              weight_version=snapshot.str_value(config_keys.RANKING_WEIGHT_VERSION),
                              comparison_group_ratio=snapshot.float_value(config_keys.COMPARISON_GROUP_RATIO))

    def _attach_sentences(self, scored: list[ScoredCourse], ranking_input: RankingInput,
                          in_comparison_group: bool) -> tuple[list[RankedCourse], list[SentenceKey]]:
        """순위마다 문장 키 · 문장 종류를 붙이고, 저장 문장이 없는 키 목록을 함께 반환함."""
        rankings: list[RankedCourse] = []
        missing: list[SentenceKey] = []
        stage = ranking_input.couple.weaker_fitness_level
        for rank, item in enumerate(scored, start=1):
            key = recommend_rules.make_sentence_key(item.course_id, ranking_input.weather_band, stage,
                                                    ranking_input.season)
            status = self.sentence_repo.get_status(key).status
            if status is SentenceStatus.MISSING:
                missing.append(key)
            rankings.append(RankedCourse(
                rank=rank, course_id=item.course_id, score=round(item.score, 4), sentence_key=key,
                sentence_type=recommend_rules.decide_sentence_type(in_comparison_group, status)))
        return rankings, missing

    def _computed_event(self, recommendation: Recommendation,
                        metadata: PipelineMetadata) -> RecommendationComputedEvent:
        """E-7 사건 본문을 만듦."""
        return RecommendationComputedEvent(
            **new_envelope_fields("RecommendationComputed", self.clock.now()),
            pseudonym_id=recommendation.pseudonym_id, region_code=recommendation.region_code,
            rankings=recommendation.rankings, computed_at=recommendation.computed_at,
            input_version=recommendation.input_version, weight_version=recommendation.weight_version,
            metadata=metadata)
