"""RAG 부품: 적재 · 정제 · 가명 처리 · 분할 · 형태소 토큰 · 임베딩 재시도(가짜 SDK)."""
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.infrastructure import rag_chunker, rag_loader
from app.infrastructure.rag_embeddings import EmbeddingError, RagEmbeddings
from app.infrastructure.rag_tokenizer import RagTokenizer, load_dictionary
from tests.unit.infrastructure.conftest import FIXTURES, blank_pdf

REQUEST = httpx.Request("POST", "https://api.openai.com/v1/embeddings")


def test_load_json_fields_strips_html_and_skips_missing(tmp_path):
    fields = rag_loader.load_json_fields(FIXTURES / "course" / "virtual-course-a.json",
                                         ["crsSummary", "crsContents", "notThere"])
    assert [name for name, _ in fields] == ["crsSummary", "crsContents"]
    assert "<br>" not in fields[0][1] and "\n" in fields[0][1]


def test_load_pages_rejects_scanned_pdf_and_unknown_type(tmp_path):
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(blank_pdf())
    with pytest.raises(rag_loader.RagSourceError, match="OCR"):
        rag_loader.load_pages(pdf)
    other = tmp_path / "a.hwp"
    other.write_text("x")
    with pytest.raises(rag_loader.RagSourceError):
        rag_loader.load_pages(other)


def test_header_footer_and_page_number_removed():
    pages = [(n, f"가상 머리말\n제{n}장 소개\n본문 첫 줄\n본문 둘째 줄\n본문 마지막 줄 {n}\n- {n} -")
             for n in range(1, 5)]
    cleaned = rag_loader.remove_headers_footers(pages)
    assert all("가상 머리말" not in text and "- " not in text for _, text in cleaned)
    assert "본문 첫 줄\n본문 둘째 줄" in cleaned[0][1]
    middle = [(n, f"머리\n본문 공통 문장\n꼬리 {n}") for n in range(1, 4)]
    assert all("본문 공통 문장" in text for _, text in rag_loader.remove_headers_footers(middle, edge_lines=1))


def test_pseudonymize_and_clean():
    text = rag_loader.pseudonymize("확인자: 홍가상 문의 010-1234-5678, 02-123-4567 a.b@example.com")
    assert "홍가상" not in text and text.count("[전화번호]") == 2 and "[이메일]" in text
    assert rag_loader.clean_text("사진=가상 제공\n본문   한 줄\n\n\n\n다음") == "본문 한 줄\n\n다음"


def test_split_and_chunk_ids_are_stable():
    pages = [(1, "1. 첫 조항입니다.\n2. 둘째 조항입니다.\n3. 셋째 조항입니다.")]
    sections = rag_chunker.split_sections(pages, r"^\d+\.\s")
    assert len(sections) == 3
    splitter = rag_chunker.build_splitter(512, 128)
    chunks = rag_chunker.chunk_sections("doc", sections, {"scope_key": "common"}, splitter)
    again = rag_chunker.chunk_sections("doc", sections, {"scope_key": "common"}, splitter)
    assert [chunk["chunk_id"] for chunk in chunks] == [chunk["chunk_id"] for chunk in again]
    assert chunks[0]["chunk_id"].startswith("doc:001:") and chunks[0]["metadata"]["page"] == 1


def test_long_section_is_split_under_token_size():
    long_text = "쉼터가 자주 있어 쉬어 가기 좋은 길입니다. " * 200
    sections = rag_chunker.split_sections([(1, long_text)], r"^\d+\.\s")
    chunks = rag_chunker.chunk_sections("doc", sections, {}, rag_chunker.build_splitter(512, 128))
    assert len(chunks) > 1


def test_tokenizer_keeps_content_words_and_proper_nouns():
    tokenizer = RagTokenizer(load_dictionary(FIXTURES / "dictionary.yaml"))
    tokens = tokenizer.tokenize("가상솔숲 둘레길은 쉼터가 15분마다 있어요")
    assert "가상솔숲둘레길" in tokens and "쉼터" in tokens and "15분" in tokens and "15분마다" not in tokens
    assert "은" not in tokens and "가" not in tokens
    assert tokenizer.tokenize("가상솔숲둘레길") == ["가상솔숲둘레길"]


class FakeOpenAi:
    def __init__(self, steps, **kwargs):
        self.steps = list(steps)
        self.calls = []
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def data(count, dim=4):
    return SimpleNamespace(data=[SimpleNamespace(index=i, embedding=[0.1] * dim) for i in reversed(range(count))])


def embeddings(steps, attempts=3):
    holder, sleeps = {}, []

    def factory(**kwargs):
        holder["client"] = FakeOpenAi(steps, **kwargs)
        return holder["client"]

    emb = RagEmbeddings("k", "text-embedding-3-small", 4, 5.0, 2, attempts, client_factory=factory, sleep=sleeps.append)
    return emb, holder["client"], sleeps


def test_embeddings_batches_and_orders():
    emb, client, _ = embeddings([data(2), data(1)])
    assert len(emb.embed_documents(["a", "b", "c"])) == 3
    assert [call["input"] for call in client.calls] == [["a", "b"], ["c"]]
    assert emb.config_key() == "openai/text-embedding-3-small/4" and emb.call_count == 2


def test_embeddings_retry_transient_then_succeed():
    rate = openai.RateLimitError("429", response=httpx.Response(429, request=REQUEST), body=None)
    emb, _, sleeps = embeddings([openai.APITimeoutError(request=REQUEST), rate, data(1)])
    assert emb.embed_query("a") == [0.1] * 4 and sleeps == [1, 2]


def test_embeddings_fail_fast_on_4xx_and_after_attempts_and_bad_dimension():
    bad = openai.AuthenticationError("401", response=httpx.Response(401, request=REQUEST), body=None)
    emb, client, _ = embeddings([bad])
    with pytest.raises(EmbeddingError):
        emb.embed_query("a")
    assert len(client.calls) == 1
    emb, _, _ = embeddings([openai.APIConnectionError(request=REQUEST)] * 2, attempts=2)
    with pytest.raises(EmbeddingError):
        emb.embed_query("a")
    emb, _, _ = embeddings([data(1, dim=3)])
    with pytest.raises(EmbeddingError):
        emb.embed_query("a")
