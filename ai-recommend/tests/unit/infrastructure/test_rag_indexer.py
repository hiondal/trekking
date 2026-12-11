"""RAG 인덱서 · 세대 저장소(가상 문서 + 가짜 임베딩, 외부 호출 없음)."""
import json

import pytest

from app.application.models import AiRecommendError
from tests.unit.infrastructure.conftest import COURSE_A, COURSE_B, blank_pdf


def chunks_of(env):
    return env["store"].read_chunks(env["store"].active())


def test_first_run_publishes_and_skips_license_type4(rag_env):
    summary = rag_env["indexer"].index_all(full=False, dry_run=False)
    assert summary.published_generation and summary.license_skipped == ["safety/virtual-card-type4.md"]
    assert summary.common_changed and summary.chunk_count == summary.embedded_count > 0
    chunks = chunks_of(rag_env)
    assert all("4유형" not in chunk["text"] for chunk in chunks)
    assert {chunk["metadata"]["scope_key"] for chunk in chunks} == {COURSE_A, COURSE_B, "route:VR1", "common"}
    pointer = json.loads(rag_env["store"].pointer.read_text())
    assert pointer["generation"] == summary.published_generation


def test_chunk_metadata_cleaning_and_pseudonymization(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    chunks = chunks_of(rag_env)
    text = "\n".join(chunk["text"] for chunk in chunks)
    assert "02-123-4567" not in text and "010-1234-5678" not in text and "safety@example.com" not in text
    assert "홍가상" not in text and "[확인자]" in text and "[전화번호]" in text and "[이메일]" in text
    assert "사진=" not in text and "<br>" not in text
    note = [chunk for chunk in chunks if chunk["metadata"]["doc_type"] == "operator_note"]
    assert {chunk["metadata"]["access_level"] for chunk in note} == {"internal"}
    assert any(chunk["text"].startswith("화장실") for chunk in note)
    sample = chunks[0]
    assert set(sample["metadata"]) >= {"source", "doc_type", "access_level", "version", "acquisition", "license",
                                       "attribution", "collected_at", "scope_key", "page", "page_end", "section",
                                       "text_hash"}
    assert sample["chunk_id"].count(":") == 2
    safety = [chunk for chunk in chunks if chunk["metadata"]["doc_type"] == "safety_guide"]
    assert len(safety) >= 4  # 번호 조항마다 1순위 경계


def test_second_run_is_noop_without_embedding(rag_env):
    first = rag_env["indexer"].index_all(full=False, dry_run=False)
    embedded = len(rag_env["embeddings"].embedded_texts)
    second = rag_env["indexer"].index_all(full=False, dry_run=False)
    assert second.published_generation is None and second.changed == [] and second.removed == []
    assert len(rag_env["embeddings"].embedded_texts) == embedded
    assert rag_env["store"].active().name == first.published_generation


def test_changed_course_reembeds_only_new_chunks_and_reports_course(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    before = len(rag_env["embeddings"].embedded_texts)
    path = rag_env["source"] / "course" / "virtual-course-b.json"
    data = json.loads(path.read_text())
    data["crsTourInfo"] = "도착점에 작은 매점이 있습니다."
    path.write_text(json.dumps(data, ensure_ascii=False))
    summary = rag_env["indexer"].index_all(full=False, dry_run=False)
    assert summary.changed == ["course/virtual-course-b.json"]
    assert summary.changed_course_ids == [COURSE_B] and not summary.common_changed
    assert summary.embedded_count == 1 and len(rag_env["embeddings"].embedded_texts) == before + 1


def test_route_change_affects_courses_on_route_and_safety_change_is_common(rag_env):
    rag_env["indexer"].index_all(full=False, dry_run=False)
    route = rag_env["source"] / "route" / "virtual-route-vr1.json"
    route.write_text(route.read_text().replace("순환 길", "순환 숲길"))
    summary = rag_env["indexer"].index_all(full=False, dry_run=False)
    assert summary.changed_course_ids == sorted([COURSE_A, COURSE_B]) and not summary.common_changed
    safety = rag_env["source"] / "safety" / "virtual-safety.md"
    safety.write_text(safety.read_text() + "\n5. 길을 잃으면 왔던 길로 돌아갑니다.\n")
    assert rag_env["indexer"].index_all(full=False, dry_run=False).common_changed


def test_removed_document_and_dry_run(rag_env):
    first = rag_env["indexer"].index_all(full=False, dry_run=False)
    (rag_env["source"] / "operator" / "virtual-note-a.md").unlink()
    dry = rag_env["indexer"].index_all(full=False, dry_run=True)
    assert dry.removed == ["operator/virtual-note-a.md"] and dry.published_generation is None
    assert rag_env["store"].active().name == first.published_generation
    summary = rag_env["indexer"].index_all(full=False, dry_run=False)
    assert summary.removed == ["operator/virtual-note-a.md"] and summary.changed_course_ids == [COURSE_A]
    assert all(chunk["metadata"]["doc_type"] != "operator_note" for chunk in chunks_of(rag_env))


def test_ocr_needed_pdf_fails_and_keeps_pointer(rag_env):
    first = rag_env["indexer"].index_all(full=False, dry_run=False)
    (rag_env["source"] / "safety" / "scan.pdf").write_bytes(blank_pdf())
    with open(rag_env["source"] / "sources.yaml", "a", encoding="utf-8") as file:
        file.write("- file: safety/scan.pdf\n  license: SELF-AUTHORED\n  doc_type: safety_guide\n"
                   "  access_level: public\n  acquisition: synthetic\n")
    with pytest.raises(AiRecommendError) as caught:
        rag_env["indexer"].index_all(full=False, dry_run=False)
    assert caught.value.code == "RAG_INDEX_FAILED" and "OCR" in caught.value.message
    assert rag_env["store"].active().name == first.published_generation


def test_embedding_failure_does_not_publish_partial_generation(rag_env):
    rag_env["embeddings"].fail_after = 3
    with pytest.raises(AiRecommendError) as caught:
        rag_env["indexer"].index_all(full=False, dry_run=False)
    assert caught.value.code == "RAG_INDEX_FAILED"
    assert rag_env["store"].active() is None
    assert not list((rag_env["store"].root / "generations").glob("g-*"))


def test_verification_failure_discards_generation(rag_env, monkeypatch):
    first = rag_env["indexer"].index_all(full=False, dry_run=False)
    (rag_env["source"] / "course" / "virtual-course-a.json").write_text(
        '{"crsSummary": "바뀐 가상 소개글입니다."}', encoding="utf-8")
    monkeypatch.setattr(rag_env["store"], "verify", lambda generation, dim: ["벡터 차원 불일치"])
    with pytest.raises(AiRecommendError):
        rag_env["indexer"].index_all(full=False, dry_run=False)
    assert rag_env["store"].active().name == first.published_generation
    assert len(list((rag_env["store"].root / "generations").glob("g-*"))) == 1


def test_keeps_three_generations(rag_env):
    path = rag_env["source"] / "route" / "virtual-route-vr1.json"
    names = []
    for round_no in range(5):
        path.write_text(json.dumps({"themedescs": f"가상 둘레길 소개 {round_no}판입니다."}, ensure_ascii=False))
        names.append(rag_env["indexer"].index_all(full=False, dry_run=False).published_generation)
    kept = sorted(path.name for path in (rag_env["store"].root / "generations").glob("g-*"))
    assert kept == sorted(names[-3:])


