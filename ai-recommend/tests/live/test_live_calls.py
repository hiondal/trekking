"""실호출 확인(RUN_LIVE=1일 때만): OpenAI 임베딩으로 가상 문서 1회 색인 + Groq 이유 문장 2조합(호출 최대 6회).

키 값은 출력하지 않음. 결과(문장 · 근거 · 토큰 · 비용)는 -s로 볼 수 있게 출력함.
"""
import os
import shutil

import pytest

from app.application.models import RecomputeJob, RecomputeJobType
from app.application.services.reason_sentence_service import ReasonSentenceService
from app.domain import rag_rules
from app.domain.entities import RagQuery, SentenceKey
from app.domain.enums import Season, SentenceType, WeatherBand
from app.infrastructure import prompts
from app.infrastructure.circuit_breaker import CircuitBreaker
from app.infrastructure.groq_gateway import GroqGateway
from app.infrastructure.rag_embeddings import RagEmbeddings
from app.infrastructure.rag_indexer import RagIndexer
from app.infrastructure.rag_retriever import RagRetriever
from app.infrastructure.rag_store import RagStore
from app.infrastructure.rate_limiter import RateLimiter
from app.infrastructure.settings import load_settings
from tests.fakes import FakeConfig, FakeOutbox, FakeQueue, FakeSentenceRepo, FakeUow, FakeUsage, FixedClock, candidate
from tests.unit.infrastructure.conftest import COURSE_A, COURSE_B, FIXTURES

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="RUN_LIVE=1일 때만 실호출")


def test_live_embedding_index_and_groq_reason_sentences(tmp_path):
    settings = load_settings()
    source = tmp_path / "rag-source"
    shutil.copytree(FIXTURES, source)
    embeddings = RagEmbeddings(settings.openai_api_key.get_secret_value(), settings.embedding_model,
                               settings.embedding_dimension, settings.embedding_timeout_seconds,
                               settings.embedding_batch_size, settings.rag_embed_max_attempts)
    store = RagStore(str(tmp_path / "rag-index"), keep=3)
    summary = RagIndexer(str(source), store, embeddings, settings.rag_chunk_size,
                         settings.rag_chunk_overlap).index_all(full=False, dry_run=False)
    index_calls = embeddings.call_count
    print(f"\n[임베딩] 청크 {summary.chunk_count}개, 색인 호출 {index_calls}회, 세대 {summary.published_generation}")
    assert summary.published_generation and store.verify(store.active(), settings.embedding_dimension) == []
    assert index_calls == 1

    retriever = RagRetriever(store, embeddings, settings.rag_top_k, settings.rag_candidate_multiplier,
                             settings.rag_vector_weight, settings.rag_bm25_weight)
    hits = retriever.retrieve(RagQuery(course_id=COURSE_B, text="여름 더운 날 걷기 그늘 오르막"))
    assert hits and all(hit.metadata["scope_key"] in {COURSE_B, "route:VR1", "common"} for hit in hits)
    print("[검색] 코스 B 상위:", [(hit.chunk_id, hit.found_in) for hit in hits])

    gateway = GroqGateway(settings.groq_api_key.get_secret_value(), settings.groq_model, settings.llm_timeout_seconds,
                          settings.llm_temperature, settings.llm_max_completion_tokens, settings.llm_reasoning_effort,
                          settings.llm_estimated_tokens, CircuitBreaker(5, 300), RateLimiter(2, 30, 200_000),
                          base_url=settings.groq_base_url)
    courses = {COURSE_A: candidate(COURSE_A, distance_km=2.5, standard_walk_minutes=70, shelter_count=3,
                                   average_shelter_interval_minutes=15.0, facility_names=["솔바람 쉼터"]),
               COURSE_B: candidate(COURSE_B, distance_km=4.0, standard_walk_minutes=130, ascent_level="HIGH",
                                   stair_level="HIGH", shelter_count=1, average_shelter_interval_minutes=60.0,
                                   facility_names=[])}
    sentences, usage, outbox = FakeSentenceRepo(courses=courses), FakeUsage(), FakeOutbox()
    service = ReasonSentenceService(sentences, retriever, gateway, usage, FakeConfig(), outbox, FakeQueue(), FakeUow(),
                                    FixedClock(), embeddings.config_key())
    keys = [SentenceKey(COURSE_A, WeatherBand.COLD, 1, Season.WINTER),
            SentenceKey(COURSE_B, WeatherBand.HOT, 2, Season.SUMMER)]
    for key in keys:
        service.generate(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
    assert 1 <= len(gateway.sent_requests) <= 6
    for record in gateway.sent_requests:
        assert set(record["fields"]) <= prompts.ALLOWED_FIELDS
    for key in keys:
        row = sentences.rows[key]
        print(f"[문장] {key.course_id[:8]} {row.sentence_type.value} {row.template_reason} 문장={row.sentence!r} "
              f"근거={row.evidence_chunk_id}")
        if row.sentence_type is SentenceType.AI:
            evidence = {row.evidence_chunk_id: next(c["text"] for c in store.read_chunks(store.active())
                                                    if c["chunk_id"] == row.evidence_chunk_id)}
            assert rag_rules.verify_citation(row.evidence_chunk_id, row.evidence_quote, evidence) == []
    print(f"[Groq] 호출 {len(gateway.sent_requests)}회, 비용 추정 {usage.snapshot.cost_usd:.6f}달러, "
          f"토큰 {usage.snapshot.prompt_tokens}/{usage.snapshot.completion_tokens}, 쿼리 임베딩 {embeddings.call_count - index_calls}회")
