"""부부 순위 계산(규칙 점수 · 비교 묶음 · 문장 키 · E-7)."""
from dataclasses import replace

import pytest

from app.application.models import HandleOutcome, RecomputeJob, RecomputeJobType
from app.application.services.ranking_service import RankingService
from app.domain.entities import CoupleInput, ReasonSentence, SentenceKey
from app.domain.enums import Season, SentenceType, WeatherBand
from app.infrastructure.rule_score_ranker import RuleScoreRanker
from tests.fakes import (
    NOW,
    FakeConfig,
    FakeOutbox,
    FakeQueue,
    FakeRecommendRepo,
    FakeSentenceRepo,
    FakeUow,
    FixedClock,
    candidate,
)

REGION = "SEOUL-NORTH"
JOB = RecomputeJob(job_type=RecomputeJobType.COUPLE_RECOMPUTE, pseudonym_id="ps_1", region_code=REGION)


class NoLlmRanker(RuleScoreRanker):
    """순위 구현이 LLM을 쓰지 않음을 확인하려고 호출 수만 셈."""

    calls = 0

    def rank(self, ranking_input, weights):
        NoLlmRanker.calls += 1
        return super().rank(ranking_input, weights)


@pytest.fixture
def parts():
    repo = FakeRecommendRepo()
    repo.replace_candidates(REGION, [candidate("c-easy", distance_km=2.0, standard_walk_minutes=60),
                                     candidate("c-hard", distance_km=9.0, standard_walk_minutes=240,
                                               ascent_level="HIGH", stair_level="HIGH")], 1)
    repo.save_couple_input(CoupleInput("ps_1", 1, "60s", REGION, 1, 1))
    sentences = FakeSentenceRepo()
    queue, outbox = FakeQueue(), FakeOutbox()
    config = FakeConfig(**{"ranking.comparison_group_ratio": 0.0})
    service = RankingService(repo, sentences, NoLlmRanker(), config, queue, outbox, FakeUow(), FixedClock())
    return service, repo, sentences, queue, outbox, config


def test_no_couple_input_means_no_calculation(parts):
    service, repo, _, queue, outbox, _ = parts
    repo.couples.clear()
    assert service.compute(JOB) is HandleOutcome.SKIPPED_NO_INPUT
    assert outbox.records == [] and queue.jobs == []


def test_rank_by_rule_score_and_publish_e7_with_keys_only(parts):
    service, repo, _, queue, outbox, _ = parts
    assert service.compute(JOB) is HandleOutcome.APPLIED
    result = repo.results[("ps_1", REGION)]
    assert [item.course_id for item in result.rankings] == ["c-easy", "c-hard"]
    event = outbox.of_type("RecommendationComputed")[0].payload
    assert set(event["rankings"][0]) == {"rank", "course_id", "score", "sentence_key", "sentence_type"}
    assert event["metadata"]["source"] == "RULE_SCORE" and event["weight_version"] == "rule-weights-v1"
    assert event["input_version"]["candidate_version"] == 1
    sentence_jobs = [job for job in queue.jobs if job.job_type is RecomputeJobType.SENTENCE_GENERATE]
    assert {job.sentence_key.course_id for job in sentence_jobs} == {"c-easy", "c-hard"}
    assert all(job.sentence_key.stage == 1 for job in sentence_jobs)


def test_same_input_version_is_idempotent(parts):
    service, _, _, queue, outbox, _ = parts
    service.compute(JOB)
    counts = (len(outbox.records), len(queue.jobs))
    assert service.compute(JOB) is HandleOutcome.SKIPPED_DUPLICATE
    assert (len(outbox.records), len(queue.jobs)) == counts


def test_zero_candidates_gives_empty_rankings(parts):
    service, repo, _, _, outbox, _ = parts
    repo.replace_candidates(REGION, [], 2)
    assert service.compute(JOB) is HandleOutcome.APPLIED
    assert outbox.of_type("RecommendationComputed")[0].payload["rankings"] == []


def test_stored_ai_sentence_and_comparison_group(parts):
    service, repo, sentences, _queue, _outbox, config = parts
    key = SentenceKey("c-easy", WeatherBand.MILD, 1, Season.WINTER)
    sentences.save(ReasonSentence(key, "쉼터 4곳이 있어요", SentenceType.AI, None, "f" * 64, NOW))
    service.compute(JOB)
    types = {item.course_id: item.sentence_type for item in repo.results[("ps_1", REGION)].rankings}
    assert types == {"c-easy": SentenceType.AI, "c-hard": SentenceType.TEMPLATE}
    config.values["ranking.comparison_group_ratio"] = 1.0
    repo.groups.clear()
    repo.couples["ps_1"] = replace(repo.couples["ps_1"], profile_version=2)
    service.compute(JOB)
    assert {item.sentence_type for item in repo.results[("ps_1", REGION)].rankings} == {
        SentenceType.COMPARISON_TEMPLATE}
    config.values["ranking.comparison_group_ratio"] = 0.0
    repo.couples["ps_1"] = replace(repo.couples["ps_1"], profile_version=3)
    service.compute(JOB)
    assert repo.groups["ps_1"] is True  # 한 번 정한 묶음은 비율이 바뀌어도 그대로


def test_withdrawn_before_save_writes_nothing(parts):
    service, repo, _, queue, outbox, _ = parts
    repo.delete_before_save = True
    assert service.compute(JOB) is HandleOutcome.SKIPPED_NO_INPUT
    assert outbox.records == [] and queue.jobs == []


def test_ranker_is_called_without_llm_and_ties_break_by_course_id():
    NoLlmRanker.calls = 0
    repo = FakeRecommendRepo()
    repo.replace_candidates(REGION, [candidate("c-b"), candidate("c-a")], 1)
    repo.save_couple_input(CoupleInput("ps_1", 2, "60s", REGION, 1, 1))
    service = RankingService(repo, FakeSentenceRepo(), NoLlmRanker(), FakeConfig(), FakeQueue(), FakeOutbox(),
                             FakeUow(), FixedClock())
    service.compute(JOB)
    assert NoLlmRanker.calls == 1
    assert [item.course_id for item in repo.results[("ps_1", REGION)].rankings] == ["c-a", "c-b"]
