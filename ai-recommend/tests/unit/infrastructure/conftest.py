"""RAG 어댑터 시험 공용 준비: 가상 원본 복사본 · 가짜 임베딩 · 인덱서 · 검색기."""
import shutil
from pathlib import Path

import pytest

from app.infrastructure.rag_indexer import RagIndexer
from app.infrastructure.rag_retriever import RagRetriever
from app.infrastructure.rag_store import RagStore
from tests.fakes import FakeEmbeddings

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "rag"
COURSE_A = "11111111-1111-4111-8111-111111111111"
COURSE_B = "22222222-2222-4222-8222-222222222222"


def blank_pdf() -> bytes:
    """글자 없는 1쪽 PDF(OCR 필요 견본)."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


@pytest.fixture
def rag_env(tmp_path):
    source = tmp_path / "rag-source"
    shutil.copytree(FIXTURES, source)
    embeddings = FakeEmbeddings()
    store = RagStore(str(tmp_path / "rag-index"), keep=3)
    indexer = RagIndexer(str(source), store, embeddings, chunk_size=512, chunk_overlap=128)
    retriever = RagRetriever(store, embeddings, top_k=5, candidate_multiplier=4, vector_weight=0.6, bm25_weight=0.4)
    return {"source": source, "store": store, "embeddings": embeddings, "indexer": indexer, "retriever": retriever,
            "tmp": tmp_path}
