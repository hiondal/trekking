"""운영 상태 · 아웃박스 중계 · 보관 기간 정리 · RAG 색인 후속 작업 · 평가 서비스."""

from app.application.models import (
    AiRecommendError,
    IndexSummary,
    OutboxRecord,
    OutboxStatus,
    RecommendationDeletedEvent,
    new_envelope_fields,
)
from app.application.services.event_relay_service import EventRelayService
from app.application.services.ops_status_service import OpsStatusService
from app.application.services.rag_eval_service import EvalCase, RagEvalService
from app.application.services.rag_index_service import RagIndexService
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.domain.entities import ReasonSentence, SentenceKey
from app.domain.enums import Season, SentenceType, TemplateReason, WeatherBand
from tests.fakes import (
    NOW,
    FakeConfig,
    FakeLlm,
    FakeOutbox,
    FakeQueue,
    FakeRecommendRepo,
    FakeRetriever,
    FakeSentenceRepo,
    FakeUow,
    FakeUsage,
    FixedClock,
    chunk,
)


def ops(repo_up=True, queue_up=True, usage=None, sentences=None):
    return OpsStatusService(FakeRecommendRepo(up=repo_up), sentences or FakeSentenceRepo(), FakeQueue(up=queue_up),
                            usage or FakeUsage(), FakeLlm(), FakeConfig(), FixedClock())


def test_readiness_up_down():
    assert ops().check_readiness().status == "READY"
    down = ops(queue_up=False).check_readiness()
    assert down.status == "NOT_READY" and down.checks.recompute_queue == "DOWN" and down.checks.database == "UP"
    assert ops(repo_up=False).check_readiness().checks.database == "DOWN"


def test_metrics_shape_without_couple_or_sentence_text():
    sentences = FakeSentenceRepo()
    key = SentenceKey("c-1", WeatherBand.MILD, 1, Season.SPRING)
    sentences.save(ReasonSentence(key, "쉼터 4곳이 있어요", SentenceType.AI, None, "f" * 64, NOW))
    sentences.save(ReasonSentence(SentenceKey("c-2", WeatherBand.MILD, 1, Season.SPRING), None, SentenceType.TEMPLATE,
                                  TemplateReason.COST_LIMIT, "f" * 64, NOW))
    metrics = ops(usage=FakeUsage(cost_usd=24.0), sentences=sentences).collect_metrics()
    body = metrics.model_dump(mode="json")
    assert body["llm_usage"]["cost_ratio"] == 0.8 and body["llm_usage"]["monthly_cap_usd"] == 30
    assert body["circuit_breaker"]["state"] == "CLOSED"
    assert body["sentence_stats"]["fallback_ratio"] == 0.5
    assert body["sentence_stats"]["template_reason_counts"] == {"COST_LIMIT": 1}
    assert "쉼터 4곳" not in str(body) and "ps_" not in str(body)


class FlakyPublisher:
    def __init__(self, fail_types=()):
        self.fail_types = set(fail_types)
        self.sent = []

    def publish(self, record):
        if record.event_type in self.fail_types:
            raise AiRecommendError("QUEUE_UNAVAILABLE", "발행 실패", 503)
        self.sent.append(record)


def deleted_event(event_type="RecommendationDeleted"):
    event = RecommendationDeletedEvent(**new_envelope_fields("RecommendationDeleted", NOW), pseudonym_id="ps_1",
                                       deleted_at=NOW)
    record = OutboxRecord.from_event(event)
    record.event_type = event_type
    return record


def test_relay_publishes_pending_and_marks_sent_or_failed():
    outbox = FakeOutbox()
    ok, bad = deleted_event(), deleted_event("Broken")
    outbox.append(ok)
    outbox.append(bad)
    publisher = FlakyPublisher({"Broken"})
    relay = EventRelayService(outbox, publisher, FakeConfig(**{"outbox.max_attempts": 2}), FakeUow())
    assert relay.relay_pending(10) == 1
    assert ok.status is OutboxStatus.SENT and bad.status is OutboxStatus.PENDING and bad.attempt_count == 1
    body = publisher.sent[0].message_body()
    assert {"event_id", "event_type", "schema_version", "occurred_at"} <= set(body)
    relay.relay_pending(10)
    assert bad.status is OutboxStatus.FAILED


class FakeRetention:
    def __init__(self):
        self.policy = None

    def purge_expired(self, now, policy):
        self.policy = policy
        return {"outbox_sent": 3}


def test_retention_uses_config_policy():
    retention = FakeRetention()
    assert RetentionCleanupService(retention, FakeConfig(), FixedClock()).purge() == {"outbox_sent": 3}
    assert (retention.policy.consent_withdrawal_days, retention.policy.llm_usage_months,
            retention.policy.processed_event_days) == (90, 13, 14)


class FakeIndexer:
    def __init__(self, summary):
        self.summary = summary

    def index_all(self, full, dry_run):
        return self.summary


def keys_repo():
    sentences = FakeSentenceRepo()
    for course in ("c-1", "c-2"):
        for stage in (1, 2):
            sentences.save(ReasonSentence(SentenceKey(course, WeatherBand.MILD, stage, Season.SPRING), None,
                                          SentenceType.TEMPLATE, TemplateReason.NO_EVIDENCE, "f" * 64, NOW))
    return sentences


def test_rag_index_enqueues_changed_courses_or_all_when_common_changed():
    summary = IndexSummary([], [], [], 10, 2, "g-2", changed_course_ids=["c-1"])
    queue = FakeQueue()
    assert RagIndexService(FakeIndexer(summary), keys_repo(), queue, FixedClock()).run(False, False).enqueued_jobs == 2
    common = IndexSummary([], [], [], 10, 2, "g-2", common_changed=True)
    assert RagIndexService(FakeIndexer(common), keys_repo(), FakeQueue(), FixedClock()).run(False, False) \
        .enqueued_jobs == 4


def test_rag_index_noop_or_dry_run_enqueues_nothing():
    noop = IndexSummary([], [], [], 0, 0, None, changed_course_ids=["c-1"])
    queue = FakeQueue()
    assert RagIndexService(FakeIndexer(noop), keys_repo(), queue, FixedClock()).run(False, False).enqueued_jobs == 0
    published = IndexSummary(["a"], [], [], 1, 1, "g-3", changed_course_ids=["c-1"])
    RagIndexService(FakeIndexer(published), keys_repo(), queue, FixedClock()).run(False, True)
    assert queue.jobs == []


def test_rag_eval_service_recall_out_of_scope_and_leak():
    own = chunk("c-1:001:aaaa", "쉼터 간격이 짧은 길", scope_key="c-1")
    common = chunk("safety:001:bbbb", "겨울 산행 안전", scope_key="common")
    leak = chunk("c-2:001:cccc", "다른 코스", scope_key="c-2")
    cases = [
        EvalCase("q1", "simple", "c-1", Season.WINTER, WeatherBand.COLD, ["쉼터 간격"], ["c-1:001:aaaa"]),
        EvalCase("q2", "out_of_scope", "c-9", Season.WINTER, WeatherBand.COLD, [], []),
        EvalCase("q3", "scope_trap", "c-1", Season.WINTER, WeatherBand.COLD, [], ["c-1:001:aaaa"]),
    ]
    clean = RagEvalService(FakeRetriever([own, common]), "hybrid", {"c-1": ["c-1", "common"]}).evaluate(cases)
    # q2(코스 c-9)에 c-1 청크가 나오면 누수 1건 · 범위 밖 실패로 셈
    assert clean.recall_at_k == 1.0 and clean.scope_leak_count == 1 and clean.out_of_scope_ratio == 0.0
    only_common = RagEvalService(FakeRetriever([common]), "vector", {}).evaluate(cases[1:2])
    assert only_common.out_of_scope_ratio == 1.0
    leaky = RagEvalService(FakeRetriever([own, leak]), "vector", {"c-1": ["c-1", "common"]}).evaluate(cases[:1])
    assert leaky.scope_leak_count == 1


def test_eval_case_parsing_rejects_unknown_type():
    raw = {"id": "q", "type": "simple", "course_id": "c-1", "season": "WINTER", "weather_band": "COLD",
           "emphasis": ["쉼터 간격"], "gold_chunk_ids": ["x"]}
    assert EvalCase.from_dict(raw).gold_chunk_ids == ["x"]
    raw["type"] = "chitchat"
    try:
        EvalCase.from_dict(raw)
    except ValueError:
        return
    raise AssertionError("모르는 유형을 받아들임")


