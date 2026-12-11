"""RetrieverPort 구현: 권한 · 범위 필터 → Vector(코사인) + BM25 각 후보 N개 → 최소-최대 정규화 가중합 → Top-K
(ai-service-design.md 6.2). 세대 포인터가 바뀌면 새 세대를 다시 엶.
"""
import logging
import threading
import time
from pathlib import Path
from typing import Any

import bm25s
import numpy as np

from app.application.models import AiRecommendError
from app.application.ports import RetrieverPort
from app.domain import rag_rules
from app.domain.entities import RagQuery, RetrievedChunk
from app.infrastructure.rag_embeddings import EmbeddingError, RagEmbeddings
from app.infrastructure.rag_store import RagStore, RagStoreError
from app.infrastructure.rag_tokenizer import RagTokenizer

logger = logging.getLogger(__name__)


class _Generation:
    """열어 둔 세대 1개(컬렉션 · BM25 · 청크 · 범위 표 · 토크나이저)."""

    def __init__(self, store: RagStore, path: Path) -> None:
        self.name = path.name
        self.collection = store.collection(path)
        self.bm25 = bm25s.BM25.load(str(path / "bm25"))
        self.chunks = store.read_chunks(path)
        self.scope_map: dict[str, list[str]] = store.read_json(path, "scope_map.json")
        self.tokenizer = RagTokenizer(store.read_json(path, "dictionary.json").get("proper_nouns", []))


class RagRetriever(RetrieverPort):
    """mode = 'hybrid'(기본, 0.6 : 0.4) 또는 'vector'(평가 비교용). last_timing_ms는 평가 기록용 처리 시간."""

    def __init__(self, store: RagStore, embeddings: RagEmbeddings, top_k: int, candidate_multiplier: int,
                 vector_weight: float, bm25_weight: float, mode: str = "hybrid") -> None:
        self.store = store
        self.embeddings = embeddings
        self.top_k = top_k
        self.candidates = top_k * candidate_multiplier
        self.vector_weight = vector_weight
        self.bm25_weight = bm25_weight
        self.mode = mode
        self._opened: _Generation | None = None
        self._lock = threading.Lock()
        self.last_timing_ms = 0.0

    def active_generation(self) -> str | None:
        """로컬 포인터가 가리키는 세대 이름(외부 호출 없음)."""
        active = self.store.active()
        return active.name if active else None

    def retrieve(self, query: RagQuery) -> list[RetrievedChunk]:
        """필터 통과 근거 최대 Top-K개. 예외: 세대 없음 · 임베딩 실패 → AiRecommendError(RAG_UNAVAILABLE, 503)."""
        generation = self._generation()
        try:
            vector = self.embeddings.embed_query(query.text)
        except EmbeddingError as error:
            raise AiRecommendError("RAG_UNAVAILABLE", f"조회문 임베딩 실패: {error}", 503) from error
        started = time.perf_counter()
        scope_keys = generation.scope_map.get(query.course_id) or rag_rules.scope_keys_for_course(query.course_id, [])
        levels = sorted(rag_rules.ROLE_LEVELS.get(query.role, frozenset()))
        if not levels:
            return []
        vector_hits = self._vector_search(generation, vector, levels, scope_keys)
        if self.mode == "vector":
            hits = vector_hits[:self.top_k]
            for rank, hit in enumerate(hits, start=1):
                hit.rank, hit.found_in = rank, ["vector"]
        else:
            bm25_hits = self._bm25_search(generation, query, scope_keys)
            hits = rag_rules.fuse_weighted(vector_hits, bm25_hits, self.vector_weight, self.bm25_weight)[:self.top_k]
        self.last_timing_ms = (time.perf_counter() - started) * 1000
        return hits

    def _generation(self) -> _Generation:
        """활성 세대를 맞춰 엶. 포인터가 바뀌었으면 새로 엶."""
        try:
            path = self.store.sync_active()
        except RagStoreError as error:
            raise AiRecommendError("RAG_UNAVAILABLE", str(error), 503) from error
        if path is None:
            raise AiRecommendError("RAG_UNAVAILABLE", "게시된 RAG 색인 세대 없음", 503)
        with self._lock:
            if self._opened is None or self._opened.name != path.name:
                self._opened = _Generation(self.store, path)
                logger.info("RAG 세대 엶 generation=%s chunks=%d", path.name, len(self._opened.chunks))
            return self._opened

    def _vector_search(self, generation: _Generation, vector: list[float], levels: list[str],
                       scope_keys: list[str]) -> list[RetrievedChunk]:
        where: dict[str, Any] = {"$and": [{"access_level": {"$in": levels}}, {"scope_key": {"$in": scope_keys}}]}
        result = generation.collection.query(query_embeddings=[vector], n_results=self.candidates, where=where,
                                             include=["documents", "metadatas", "distances"])
        hits = []
        for chunk_id, text, metadata, distance in zip(result["ids"][0], result["documents"][0],
                                                      result["metadatas"][0], result["distances"][0], strict=True):
            hits.append(RetrievedChunk(chunk_id=chunk_id, text=text, metadata=dict(metadata),
                                       score=1.0 - float(distance), rag_generation=generation.name))
        return hits

    def _bm25_search(self, generation: _Generation, query: RagQuery, scope_keys: list[str]) -> list[RetrievedChunk]:
        tokens = [token for token in generation.tokenizer.tokenize(query.text) if token in generation.bm25.vocab_dict]
        if not tokens:
            return []
        mask = np.array([1.0 if rag_rules.is_chunk_allowed(chunk["metadata"], query.role, scope_keys) else 0.0
                         for chunk in generation.chunks], dtype=np.float32)
        scores = generation.bm25.get_scores(tokens, weight_mask=mask)
        order = np.argsort(-scores, kind="stable")[:self.candidates]
        hits = []
        for index in order:
            if scores[index] <= 0:
                break
            chunk = generation.chunks[int(index)]
            hits.append(RetrievedChunk(chunk_id=chunk["chunk_id"], text=chunk["text"], metadata=dict(chunk["metadata"]),
                                       score=float(scores[index]), rag_generation=generation.name))
        return hits
