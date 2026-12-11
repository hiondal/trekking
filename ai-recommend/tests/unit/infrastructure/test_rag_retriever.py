"""RAG 검색기: 권한 · 범위 필터 · hybrid 융합 · vector 모드 · 세대 교체 · 오류."""
import json

import pytest

from app.application.models import AiRecommendError
from app.domain.entities import RagQuery
from app.infrastructure.rag_embeddings import EmbeddingError
from app.infrastructure.rag_retriever import RagRetriever
from tests.unit.infrastructure.conftest import COURSE_A, COURSE_B

QUERY = "겨울 추운 날 걷기 쉼터 간격 짧은 거리 쉬어 가기 좋은 길"


def test_no_published_generation_is_rag_unavailable(rag_env):
    with pytest.raises(AiRecommendError) as caught:
        rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=QUERY))
    assert caught.value.code == "RAG_UNAVAILABLE" and caught.value.status_code == 503
    assert rag_env["retriever"].active_generation() is None


def test_hybrid_returns_top5_in_course_scope_only(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    hits = rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=QUERY))
    assert 0 < len(hits) <= 5
    allowed = {COURSE_A, "route:VR1", "common"}
    assert {hit.metadata["scope_key"] for hit in hits} <= allowed
    assert all(hit.rag_generation == rag_env["store"].active().name for hit in hits)
    assert [hit.rank for hit in hits] == list(range(1, len(hits) + 1))
    assert hits == sorted(hits, key=lambda hit: -hit.score)


def test_course_b_never_sees_course_a_or_its_internal_note(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    for text in (QUERY, "화장실 쉼터 계단 그늘 솔바람 쉼터 개울", "가상 물소리길 1코스"):
        hits = rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_B, text=text))
        assert all(hit.metadata["scope_key"] in {COURSE_B, "route:VR1", "common"} for hit in hits)


def test_internal_operator_note_visible_to_ai_worker_and_hidden_from_unknown_role(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    text = "화장실 쉼터 계단 그늘 현장 확인"
    hits = rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=text))
    assert any(hit.metadata["access_level"] == "internal" for hit in hits)
    assert rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=text, role="guest")) == []


def test_bm25_proper_noun_with_or_without_space(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    generation = rag_env["retriever"]._generation()
    spaced = generation.tokenizer.tokenize("가상솔숲 둘레길")
    joined = generation.tokenizer.tokenize("가상솔숲둘레길")
    assert "가상솔숲둘레길" in spaced and "가상솔숲둘레길" in joined


def test_vector_mode_and_unknown_course_scope(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    vector = RagRetriever(rag_env["store"], rag_env["embeddings"], 5, 4, 0.6, 0.4, mode="vector")
    hits = vector.retrieve(RagQuery(course_id=COURSE_A, text=QUERY))
    assert hits and all(hit.found_in == ["vector"] for hit in hits)
    unknown = rag_env["retriever"].retrieve(RagQuery(course_id="99999999-9999-4999-8999-999999999999", text=QUERY))
    assert {hit.metadata["scope_key"] for hit in unknown} <= {"common"}


def test_query_embedding_failure_is_rag_unavailable(rag_env, monkeypatch):
    rag_env["indexer"].index_all(full=False, dry_run=False)

    def fail(text):
        raise EmbeddingError("임베딩 실패")

    monkeypatch.setattr(rag_env["embeddings"], "embed_query", fail)
    with pytest.raises(AiRecommendError) as caught:
        rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=QUERY))
    assert caught.value.code == "RAG_UNAVAILABLE"


def test_retriever_reopens_when_pointer_moves(rag_env):
    first = rag_env["indexer"].index_all(full=False, dry_run=False).published_generation
    rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=QUERY))
    path = rag_env["source"] / "course" / "virtual-course-a.json"
    data = json.loads(path.read_text())
    data["crsSummary"] = "새로 고친 가상 소개글입니다. 쉼터 간격이 짧아 쉬어 가기 좋습니다."
    path.write_text(json.dumps(data, ensure_ascii=False))
    second = rag_env["indexer"].index_all(full=False, dry_run=False).published_generation
    hits = rag_env["retriever"].retrieve(RagQuery(course_id=COURSE_A, text=QUERY))
    assert first != second and {hit.rag_generation for hit in hits} == {second}
