"""이유 문장 품질 규칙: 코스 근거 0건 → NO_EVIDENCE, 출처 우선순위, 코스 근거 인용 재작성, 사실 대조 재작성 1회."""
from app.application.models import HandleOutcome, RecomputeJob, RecomputeJobType
from app.application.services.reason_sentence_service import ReasonSentenceService
from app.domain.entities import SentenceKey
from app.domain.enums import Season, SentenceType, TemplateReason, WeatherBand
from tests.fakes import (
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
COMMON_TEXT = "쉼터 간격이 짧은 길을 고르면 두 사람 모두 무리 없이 끝까지 걸을 수 있습니다"
COMMON_QUOTE = "쉼터 간격이 짧은 길을 고르면 두 사람 모두 무리 없이"
COURSE_TEXT = "소나무 그늘이 길게 이어져 여름 더운 날에도 햇볕을 피해 천천히 걷기 좋습니다"
COURSE_QUOTE = "소나무 그늘이 길게 이어져 여름 더운 날에도 햇볕을 피해"
COMMON = chunk("s1", COMMON_TEXT, scope_key="common")
COURSE = chunk("k1", COURSE_TEXT)


def build(llm, evidence, course=None):
    sentences = FakeSentenceRepo(courses={"c-1": course or candidate("c-1")})
    outbox = FakeOutbox()
    service = ReasonSentenceService(sentences, FakeRetriever(evidence), llm, FakeUsage(), FakeConfig(), outbox,
                                    FakeQueue(), FakeUow(), FixedClock(), "openai/text-embedding-3-small/1536")
    return service, sentences, outbox


def test_common_only_evidence_is_no_evidence_without_llm_call():
    llm = FakeLlm([generation("쉼터 간격이 짧아 편해요", "s1", COMMON_QUOTE)])
    service, sentences, outbox = build(llm, [COMMON])
    assert service.generate(JOB) is HandleOutcome.APPLIED
    row = sentences.rows[KEY]
    assert row.template_reason is TemplateReason.NO_EVIDENCE and llm.calls == []
    assert outbox.of_type("ReasonSentencePublished")[0].payload["metadata"]["source"] == "TEMPLATE"


def test_evidence_is_sent_course_first():
    llm = FakeLlm([generation("소나무 그늘이 이어져 시원해요", "k1", COURSE_QUOTE)])
    service, sentences, _ = build(llm, [COMMON, COURSE])
    service.generate(JOB)
    assert [item.chunk_id for item in llm.calls[0]["evidence"]] == ["k1", "s1"]
    assert sentences.rows[KEY].evidence_chunk_id == "k1"


def test_common_citation_is_rewritten_to_course_citation():
    llm = FakeLlm([generation("쉼터 간격이 짧아 편해요", "s1", COMMON_QUOTE),
                   generation("소나무 그늘이 이어져 시원해요", "k1", COURSE_QUOTE)])
    service, sentences, _ = build(llm, [COMMON, COURSE])
    service.generate(JOB)
    row = sentences.rows[KEY]
    assert row.sentence_type is SentenceType.AI and row.evidence_chunk_id == "k1"
    assert "이 코스 근거" in llm.calls[1]["feedback"] and "k1" in llm.calls[1]["feedback"]


def test_common_citation_every_time_ends_citation_failed():
    llm = FakeLlm([generation("쉼터 간격이 짧아 편해요", "s1", COMMON_QUOTE)] * 3)
    service, sentences, _ = build(llm, [COMMON, COURSE])
    service.generate(JOB)
    assert sentences.rows[KEY].template_reason is TemplateReason.CITATION_FAILED and len(llm.calls) == 3


def test_fact_violation_rewritten_once_then_saved():
    sparse = candidate("c-1", shelter_count=1, average_shelter_interval_minutes=39.0, max_shelter_interval_minutes=40)
    llm = FakeLlm([generation("쉼터가 많아 쉬어 가기 좋아요", "k1", COURSE_QUOTE),
                   generation("소나무 그늘이 이어져 시원해요", "k1", COURSE_QUOTE)])
    service, sentences, outbox = build(llm, [COURSE], course=sparse)
    service.generate(JOB)
    row = sentences.rows[KEY]
    assert row.sentence_type is SentenceType.AI and row.sentence == "소나무 그늘이 이어져 시원해요"
    assert "쉼터_수가 1" in llm.calls[1]["feedback"] and len(llm.calls) == 2
    assert outbox.of_type("ReasonSentencePublished")[0].payload["metadata"]["source"] == "LLM"


def test_fact_violation_twice_falls_back_to_template_without_saving_text():
    sparse = candidate("c-1", shelter_count=1, average_shelter_interval_minutes=39.0)
    llm = FakeLlm([generation("쉼터가 많아 쉬어 가기 좋아요", "k1", COURSE_QUOTE),
                   generation("쉼터 간격이 짧아 편해요", "k1", COURSE_QUOTE)])
    service, sentences, outbox = build(llm, [COURSE], course=sparse)
    service.generate(JOB)
    row = sentences.rows[KEY]
    assert row.sentence_type is SentenceType.TEMPLATE and row.template_reason is TemplateReason.VALIDATION_NUMBER
    assert row.sentence is None and len(llm.calls) == 2
    payload = outbox.of_type("ReasonSentencePublished")[0].payload
    assert payload["metadata"]["source"] == "TEMPLATE" and "쉼터가 많아" not in str(payload)


def test_toilet_fact_violation_maps_to_facility_reason():
    no_toilet = candidate("c-1", facility_names=["솔샘 쉼터"])
    llm = FakeLlm([generation("화장실이 가까워 편해요", "k1", COURSE_QUOTE)] * 2)
    service, sentences, _ = build(llm, [COURSE], course=no_toilet)
    service.generate(JOB)
    assert sentences.rows[KEY].template_reason is TemplateReason.VALIDATION_FACILITY_NAME


def test_fact_rewrite_respects_per_key_call_limit():
    sparse = candidate("c-1", shelter_count=1)
    llm = FakeLlm([generation("쉼터가 많아 쉬어 가기 좋아요", "k1", COURSE_QUOTE)] * 3)
    service = ReasonSentenceService(
        FakeSentenceRepo(courses={"c-1": sparse}), FakeRetriever([COURSE]), llm, FakeUsage(),
        FakeConfig(llm__max_llm_calls_per_key=1), FakeOutbox(), FakeQueue(), FakeUow(), FixedClock(), "e/1")
    service.generate(JOB)
    assert len(llm.calls) == 1 and service.sentence_repo.rows[KEY].template_reason is TemplateReason.VALIDATION_NUMBER
