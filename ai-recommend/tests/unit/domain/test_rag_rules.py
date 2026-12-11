"""RAG 권한 · 범위 · 라이선스 · 조회문 · 융합 · 인용 검증 규칙."""
import pytest

from app.domain import rag_rules, sentence_rules
from app.domain.enums import DocType, Season, WeatherBand
from tests.fakes import candidate, chunk


def test_license_gate_allows_only_open_licenses():
    for code in ("KOGL-Type1", "KOGL-Type1-text-only", "KR-PUBLIC-DATA-UNRESTRICTED", "SELF-AUTHORED"):
        assert rag_rules.is_license_indexable(code)
    for code in ("KOGL-Type3", "KOGL-Type4", None, "ALL-RIGHTS-RESERVED"):
        assert not rag_rules.is_license_indexable(code)


def test_scope_keys():
    assert rag_rules.scope_key(DocType.SAFETY_GUIDE, None, None) == "common"
    assert rag_rules.scope_key(DocType.ROUTE_INTRO, None, "R1") == "route:R1"
    assert rag_rules.scope_key(DocType.COURSE_INTRO, "c-1", "R1") == "c-1"
    with pytest.raises(ValueError):
        rag_rules.scope_key(DocType.OPERATOR_NOTE, None, None)
    with pytest.raises(ValueError):
        rag_rules.scope_key(DocType.ROUTE_INTRO, "c-1", None)
    assert rag_rules.scope_keys_for_course("c-1", ["R2", "R1", "R1"]) == ["c-1", "route:R1", "route:R2", "common"]


def test_chunk_filter_by_role_level_and_scope():
    keys = rag_rules.scope_keys_for_course("c-1", [])
    assert rag_rules.is_chunk_allowed({"access_level": "internal", "scope_key": "c-1"}, "ai-worker", keys)
    assert rag_rules.is_chunk_allowed({"access_level": "public", "scope_key": "common"}, "ai-worker", keys)
    assert not rag_rules.is_chunk_allowed({"access_level": "public", "scope_key": "c-2"}, "ai-worker", keys)
    assert not rag_rules.is_chunk_allowed({"access_level": "restricted", "scope_key": "c-1"}, "ai-worker", keys)
    assert not rag_rules.is_chunk_allowed({"access_level": "public", "scope_key": "c-1"}, "guest", keys)


def test_query_has_no_stage_or_couple_info_and_is_deterministic():
    material = sentence_rules.select_material(candidate("c-1"), WeatherBand.COLD, Season.WINTER, 1)
    query = rag_rules.build_query(material, "c-1")
    assert query.text == "겨울 추운 날 걷기 쉼터 간격 짧은 거리 걷는 시간 쉬어 가기 좋은 길"
    assert query.role == "ai-worker" and query.course_id == "c-1"
    assert query.text == rag_rules.query_text(Season.WINTER, WeatherBand.COLD, material.emphasis)


def test_weighted_fusion_normalizes_and_zero_fills_missing_side():
    vector = [chunk("a", "가", score=0.9), chunk("b", "나", score=0.5)]
    for item, score in zip(vector, (0.9, 0.5), strict=True):
        item.score = score
    bm25 = [chunk("b", "나"), chunk("c", "다")]
    bm25[0].score, bm25[1].score = 4.0, 2.0
    fused = rag_rules.fuse_weighted(vector, bm25, 0.6, 0.4)
    assert [item.chunk_id for item in fused] == ["a", "b", "c"]
    assert [item.rank for item in fused] == [1, 2, 3]
    assert fused[0].score == pytest.approx(0.6) and fused[1].score == pytest.approx(0.4)
    assert fused[1].found_in == ["vector", "bm25"]


def test_citation_verification_failures():
    evidence = {"k1": "쉼터가 평균 15분마다 있어 쉬어 가며 걷기 좋은 숲길입니다"}
    assert rag_rules.verify_citation("k1", "쉼터가 평균 15분마다 있어 쉬어 가며", evidence) == []
    assert rag_rules.verify_citation("k1", "쉼터가 평균  15분마다\n있어 쉬어 가며", evidence) == []
    assert rag_rules.verify_citation("", "x" * 30, evidence) == ["chunk_id가 비어 있음"]
    assert rag_rules.verify_citation("k9", "x" * 30, evidence)[0].startswith("chunk_id k9")
    assert "인용문이 비어 있음" in rag_rules.verify_citation("k1", " ", evidence)
    assert any("길이" in reason for reason in rag_rules.verify_citation("k1", "쉼터가 평균", evidence))
    assert any("그대로 없음" in reason
               for reason in rag_rules.verify_citation("k1", "그늘이 많아 여름에도 시원한 숲길입니다", evidence))


def test_evidence_fingerprint_is_order_independent():
    first = [chunk("a", "가나다"), chunk("b", "라마바")]
    assert rag_rules.evidence_fingerprint(first) == rag_rules.evidence_fingerprint(list(reversed(first)))
    assert rag_rules.evidence_fingerprint([]) != rag_rules.evidence_fingerprint(first)
