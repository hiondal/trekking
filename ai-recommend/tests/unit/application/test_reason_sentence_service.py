"""이유 문장 흐름: 근거 → LLM(재시도 · 인용 재작성) → 출력 검사 → 저장 + E-9, 비용 한도 · 폴백 · 밤 재시도."""
import pytest

from app.application.models import (
    AiRecommendError,
    HandleOutcome,
    LanguageModelError,
    LlmErrorKind,
    RecomputeJob,
    RecomputeJobType,
)
from app.application.services.reason_sentence_service import ReasonSentenceService
from app.domain.entities import ReasonSentence, SentenceKey
from app.domain.enums import Season, SentenceType, TemplateReason, WeatherBand
from tests.fakes import (
    NOW,
    FakeConfig,
    FakeLlm,
    FakeOutbox,
    FakeQueue,
    FakeRetriever,
    FakeSentenceRepo,
    FakeUow,
    FakeUsage,
    FixedClock,
    candidate,
    chunk,
    generation,
)

KEY = SentenceKey("c-1", WeatherBand.COLD, 1, Season.WINTER)
JOB = RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=KEY)
TEXT = "쉼터가 평균 15분마다 있어 쉬어 가며 걷기 좋은 숲길입니다"
QUOTE = "쉼터가 평균 15분마다 있어 쉬어 가며 걷기"
GOOD = generation("쉼터 4곳이 평균 15분마다 있어 쉬기 좋아요", "k1", QUOTE)


def build(llm, retriever=None, usage=None, config=None, sentences=None):
    sentences = sentences or FakeSentenceRepo(courses={"c-1": candidate("c-1")})
    parts = {"sentences": sentences, "outbox": FakeOutbox(), "queue": FakeQueue(), "usage": usage or FakeUsage(),
             "clock": FixedClock(), "llm": llm}
    parts["service"] = ReasonSentenceService(
        sentences, retriever or FakeRetriever([chunk("k1", TEXT)]), llm, parts["usage"], config or FakeConfig(),
        parts["outbox"], parts["queue"], FakeUow(), parts["clock"], "openai/text-embedding-3-small/1536")
    return parts


def saved(parts) -> ReasonSentence:
    return parts["sentences"].rows[KEY]


def test_ai_sentence_saved_with_evidence_and_e9_without_quote():
    parts = build(FakeLlm([GOOD]))
    assert parts["service"].generate(JOB) is HandleOutcome.APPLIED
    row = saved(parts)
    assert row.sentence_type is SentenceType.AI and row.evidence_chunk_id == "k1"
    assert row.evidence_quote == QUOTE and row.rag_generation == "g-test" and row.evidence_source.startswith("가상")
    e9 = parts["outbox"].of_type("ReasonSentencePublished")
    assert len(e9) == 1 and e9[0].payload["sentence_type"] == "AI"
    assert "evidence_quote" not in e9[0].payload and QUOTE not in str(e9[0].payload)
    assert e9[0].payload["metadata"]["source"] == "LLM"
    assert parts["usage"].calls == 1


def test_llm_payload_has_only_allowlist_material():
    parts = build(FakeLlm([GOOD]))
    parts["service"].generate(JOB)
    material = parts["llm"].calls[0]["material"]
    assert set(material.to_payload()) == {"distance_km", "standard_walk_minutes", "shelter_count",
                                          "average_shelter_interval_minutes", "last_checked_date",
                                          "weather_band_label", "season_label", "emphasis"}
    assert not hasattr(material, "stage") and "ps_" not in str(material)


def test_reuse_same_fingerprint_calls_llm_zero_times():
    parts = build(FakeLlm([GOOD]))
    parts["service"].generate(JOB)
    llm2 = FakeLlm([GOOD])
    again = build(llm2, sentences=parts["sentences"])
    assert again["service"].generate(JOB) is HandleOutcome.REUSED
    assert llm2.calls == [] and again["outbox"].records == []


def test_cost_limit_makes_template_without_call():
    llm = FakeLlm([GOOD])
    parts = build(llm, usage=FakeUsage(cost_usd=30.0))
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.COST_LIMIT and llm.calls == []
    e9 = parts["outbox"].of_type("ReasonSentencePublished")[0].payload
    assert e9["sentence"] is None and e9["template_reason"] == "COST_LIMIT"


def test_no_evidence_makes_template_without_call():
    llm = FakeLlm([GOOD])
    parts = build(llm, retriever=FakeRetriever([]))
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.NO_EVIDENCE and llm.calls == []


def test_llm_empty_sentences_is_no_evidence():
    parts = build(FakeLlm([generation(None)]))
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.NO_EVIDENCE and saved(parts).sentence is None


def test_citation_failure_rewrites_with_feedback_then_passes():
    bad = generation("쉼터 4곳이 평균 15분마다 있어 쉬기 좋아요", "k1", "그늘이 많아 여름에도 시원한 숲길이에요")
    llm = FakeLlm([bad, GOOD])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).sentence_type is SentenceType.AI
    assert llm.calls[0]["feedback"] == "" and "그대로 없음" in llm.calls[1]["feedback"]


def test_citation_failing_three_times_is_citation_failed_and_max_three_calls():
    bad = generation("쉼터 4곳이 있어요", "k9", "x" * 30)
    llm = FakeLlm([bad, bad, bad, bad, bad])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.CITATION_FAILED
    assert len(llm.calls) == 3 and saved(parts).sentence is None


def test_invalid_output_counts_as_rewrite():
    invalid = LanguageModelError(LlmErrorKind.INVALID_OUTPUT, "JSON 아님")
    llm = FakeLlm([invalid, GOOD])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).sentence_type is SentenceType.AI and "JSON" in llm.calls[1]["feedback"]


def test_retryable_errors_retry_twice_with_backoff_and_retry_after():
    rate = LanguageModelError(LlmErrorKind.RETRYABLE, "429", retry_after_seconds=2.0)
    timeout = LanguageModelError(LlmErrorKind.RETRYABLE, "시간 초과")
    llm = FakeLlm([rate, timeout, GOOD])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).sentence_type is SentenceType.AI
    assert parts["clock"].sleeps[0] == 2.0 and len(parts["clock"].sleeps) == 2


def test_retries_exhausted_is_generation_failed_and_nightly_target():
    err = LanguageModelError(LlmErrorKind.RETRYABLE, "시간 초과")
    llm = FakeLlm([err, err, err, err])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.GENERATION_FAILED and len(llm.calls) == 3
    assert parts["service"].enqueue_nightly_retries() == 1
    assert parts["queue"].jobs[0].sentence_key == KEY


def test_retry_after_longer_than_max_wait_gives_up_immediately():
    llm = FakeLlm([LanguageModelError(LlmErrorKind.RETRYABLE, "429", retry_after_seconds=60.0), GOOD])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.GENERATION_FAILED and len(llm.calls) == 1


@pytest.mark.parametrize(("kind", "reason"), [(LlmErrorKind.CIRCUIT_OPEN, TemplateReason.CIRCUIT_OPEN),
                                              (LlmErrorKind.ALLOWLIST_VIOLATION, TemplateReason.GENERATION_FAILED)])
def test_breaker_open_or_allowlist_violation_no_retry(kind, reason):
    llm = FakeLlm([LanguageModelError(kind, "막힘", was_called=False), GOOD])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is reason and len(llm.calls) == 1 and parts["usage"].calls == 0


def test_output_check_failure_discards_sentence():
    llm = FakeLlm([generation("무릎이 좋아져요 쉼터 4곳이 있어요", "k1", QUOTE)])
    parts = build(llm)
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.VALIDATION_FORBIDDEN_WORD
    assert saved(parts).sentence is None and "좋아져요" not in str(parts["outbox"].records[0].payload)
    assert parts["service"].enqueue_nightly_retries() == 0


def test_retriever_failure_keeps_stored_ai_or_marks_generation_failed():
    unavailable = AiRecommendError("RAG_UNAVAILABLE", "색인 없음", 503)
    llm = FakeLlm([GOOD])
    parts = build(llm, retriever=FakeRetriever(error=unavailable))
    parts["service"].generate(JOB)
    assert saved(parts).template_reason is TemplateReason.GENERATION_FAILED and llm.calls == []
    parts["sentences"].save(ReasonSentence(KEY, "쉼터 4곳이 있어요", SentenceType.AI, None, "f" * 64, NOW))
    assert parts["service"].generate(JOB) is HandleOutcome.REUSED
    assert saved(parts).sentence_type is SentenceType.AI


def test_cost_alert_event_written_once_when_crossing_80_percent():
    usage = FakeUsage(cost_usd=23.9999)
    parts = build(FakeLlm([GOOD]), usage=usage)
    parts["service"].generate(JOB)
    alerts = parts["outbox"].of_type("LlmCostThresholdReached")
    assert len(alerts) == 1 and alerts[0].payload["cost_ratio"] >= 0.8


def test_full_llm_outage_still_saves_templates_for_every_key():
    err = LanguageModelError(LlmErrorKind.CIRCUIT_OPEN, "차단기 열림", was_called=False)
    sentences = FakeSentenceRepo(courses={f"c-{n}": candidate(f"c-{n}") for n in range(5)})
    parts = build(FakeLlm([err] * 5), sentences=sentences)
    for n in range(5):
        key = SentenceKey(f"c-{n}", WeatherBand.COLD, 1, Season.WINTER)
        parts["service"].generate(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
    assert all(row.sentence_type is SentenceType.TEMPLATE for row in sentences.rows.values())
    assert len(sentences.rows) == 5


def test_missing_course_material_is_skipped_and_bad_job_raises():
    parts = build(FakeLlm([GOOD]), sentences=FakeSentenceRepo())
    assert parts["service"].generate(JOB) is HandleOutcome.SKIPPED_NO_INPUT
    with pytest.raises(ValueError):
        parts["service"].generate(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE))
