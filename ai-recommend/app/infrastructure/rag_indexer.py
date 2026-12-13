"""DocumentIndexerPort 구현: sources.yaml → 변경 판정 · 라이선스 관문 → 로드 · 정제 · 가명처리 · 청킹 → 임베딩 →
새 세대 쓰기 · 검증 → 포인터 교체(ai-service-design.md 6.1).
"""
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.application.models import AiRecommendError, IndexSummary
from app.application.ports import DocumentIndexerPort
from app.domain import rag_rules
from app.domain.enums import DocType
from app.infrastructure.rag_chunker import Section, build_splitter, chunk_sections, split_sections
from app.infrastructure.rag_embeddings import EmbeddingError, RagEmbeddings
from app.infrastructure.rag_loader import (
    RagSourceError,
    clean_text,
    load_json_fields,
    load_pages,
    pseudonymize,
    remove_headers_footers,
)
from app.infrastructure.rag_store import RagStore, RagStoreError
from app.infrastructure.rag_tokenizer import RagTokenizer, load_dictionary

logger = logging.getLogger(__name__)

PIPELINE_VERSION = "rag-pipeline-v1"  # 정제 · 가명처리 · 청킹 코드가 바뀌면 올림(문서 프로필 재료)

# 유형별 1순위 경계(줄 머리 정규식). JSON 문서는 서술 칸이 1순위 경계라 정규식을 쓰지 않음
HARD_BOUNDARIES: dict[DocType, str] = {
    DocType.SAFETY_GUIDE: r"^(제\s?\d+\s?조|\d+\.\s|[■□○●▶]\s?|#{1,3} )",
    DocType.OPERATOR_NOTE: r"^(?:#{1,3}\s*|[-*]\s*|\d+\.\s*|[■□○●▶]\s?)?(?:화장실|쉼터|계단|그늘)",
    DocType.COURSE_INTRO: r"^#{1,3} ",
    DocType.ROUTE_INTRO: r"^#{1,3} ",
}
# JSON 원문에서 색인할 서술 칸(두루누비 코스 목록 S01 · 길 목록 S02). sources.yaml fields로 바꿀 수 있음
JSON_FIELDS: dict[DocType, list[str]] = {
    DocType.COURSE_INTRO: ["crsSummary", "crsContents", "crsTourInfo", "travelerinfo"],
    DocType.ROUTE_INTRO: ["themedescs", "linemsg"],
}
_INHERITED = ("doc_type", "access_level", "version", "acquisition", "license", "source_url", "attribution")


@dataclass(frozen=True)
class SourceEntry:
    """sources.yaml 한 항목(파일 · 라이선스 · 등급 · 범위)."""

    file: str
    doc_type: DocType
    access_level: str
    license: str | None
    raw: dict[str, Any]
    course_id: str | None = None
    route_key: str | None = None

    @property
    def scope_key(self) -> str:
        return rag_rules.scope_key(self.doc_type, self.course_id, self.route_key)

    def policy(self) -> str:
        """처리 정책 지문: 메타데이터 · 서술 칸 지정이 바뀌면 다시 처리함."""
        return hashlib.sha256(json.dumps(self.raw, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    def base_metadata(self) -> dict[str, str | int | float | bool]:
        meta: dict[str, str | int | float | bool] = {"source": self.file, "scope_key": self.scope_key}
        for name in _INHERITED:
            value = self.raw.get(name)
            if value is not None:
                meta[name] = str(value)
        collected = self.raw.get("effective_date") or self.raw.get("collected_at")
        if collected is not None:
            meta["collected_at"] = str(collected)
        if self.course_id:
            meta["course_id"] = self.course_id
        return meta


@dataclass
class _Plan:
    """변경 판정 결과."""

    entries: list[SourceEntry]
    fingerprints: dict[str, str]
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    license_skipped: list[str] = field(default_factory=list)
    reuse_all_vectors: bool = True


def read_sources(source_dir: Path) -> list[SourceEntry]:
    """sources.yaml을 읽어 항목 목록을 만듦. 예외: 형식 오류면 AiRecommendError(RAG_INDEX_FAILED)."""
    path = source_dir / "sources.yaml"
    if not path.exists():
        raise AiRecommendError("RAG_INDEX_FAILED", f"원본 목록 없음: {path}", 500)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(data, list):
        raise AiRecommendError("RAG_INDEX_FAILED", "sources.yaml은 목록이어야 함", 500)
    entries = []
    for item in data:
        try:
            entry = SourceEntry(
                file=str(item["file"]), doc_type=DocType(item["doc_type"]),
                access_level=str(item.get("access_level", "public")), license=item.get("license"),
                raw={key: value for key, value in item.items()},
                course_id=str(item["course_id"]) if item.get("course_id") else None,
                route_key=str(item["route_key"]) if item.get("route_key") else None)
            _ = entry.scope_key  # 범위 키를 만들 수 없으면 기록 누락
        except (KeyError, ValueError, TypeError) as error:
            raise AiRecommendError("RAG_INDEX_FAILED", f"sources.yaml 항목 오류: {error}", 500) from error
        entries.append(entry)
    return entries


def build_scope_map(entries: list[SourceEntry]) -> dict[str, list[str]]:
    """코스 번호 → 범위 키 목록(자기 코스 + 속한 길 + 공통). 코스 소개의 route_key로 길을 잇음."""
    routes: dict[str, set[str]] = {}
    for entry in entries:
        if entry.course_id:
            bucket = routes.setdefault(entry.course_id, set())
            if entry.route_key:
                bucket.add(entry.route_key)
    return {course_id: rag_rules.scope_keys_for_course(course_id, sorted(keys))
            for course_id, keys in sorted(routes.items())}


class RagIndexer(DocumentIndexerPort):
    """색인 배치 1회 = 새 세대 1개. 실패하면 세대를 버리고 포인터는 그대로 둠."""

    def __init__(self, source_dir: str, store: RagStore, embeddings: RagEmbeddings, chunk_size: int,
                 chunk_overlap: int) -> None:
        self.source_dir = Path(source_dir)
        self.store = store
        self.embeddings = embeddings
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def index_all(self, full: bool, dry_run: bool) -> IndexSummary:
        """원본을 색인해 새 세대로 게시함. 변경 없으면(no-op) 아무것도 쓰지 않음.

        예외: OCR 필요 · 임베딩 실패 · 검증 · 게시 실패 → AiRecommendError(RAG_INDEX_FAILED, 500).
        """
        entries = read_sources(self.source_dir)
        proper_nouns = load_dictionary(self.source_dir / "dictionary.yaml")
        profile = self._profile(proper_nouns)
        previous = self.store.active()
        manifest = self.store.read_json(previous, "manifest.json") if previous else None
        plan = self._plan(entries, profile, manifest, full)
        summary = IndexSummary(changed=plan.changed, removed=plan.removed, license_skipped=plan.license_skipped,
                               chunk_count=0, embedded_count=0, published_generation=None)
        if dry_run:
            return summary
        if previous is not None and not plan.changed and not plan.removed and plan.reuse_all_vectors:
            logger.info("RAG 색인 변경 없음(no-op) generation=%s", previous.name)
            try:
                if self.store.ensure_remote(previous):
                    logger.warning("원격 포인터 없음 → 로컬 활성 세대를 다시 게시 generation=%s", previous.name)
                    summary.published_generation = previous.name
            except RagStoreError as error:
                raise AiRecommendError("RAG_INDEX_FAILED", f"원격 세대 재게시 실패: {error}", 500) from error
            return summary
        return self._build(entries, plan, profile, proper_nouns, previous, summary)

    # ───────── 변경 판정 ─────────
    def _profile(self, proper_nouns: list[str]) -> str:
        """문서 프로필 지문: 청킹 값 · 경계 규칙 · 사전 · 파이프라인 판."""
        material = {"pipeline": PIPELINE_VERSION, "size": self.chunk_size, "overlap": self.chunk_overlap,
                    "boundaries": {key.value: value for key, value in HARD_BOUNDARIES.items()},
                    "json_fields": {key.value: value for key, value in JSON_FIELDS.items()},
                    "dictionary": sorted(proper_nouns)}
        return hashlib.sha256(json.dumps(material, sort_keys=True).encode("utf-8")).hexdigest()

    def _plan(self, entries: list[SourceEntry], profile: str, manifest: dict[str, Any] | None, full: bool) -> _Plan:
        old_docs: dict[str, Any] = (manifest or {}).get("documents", {})
        same_profile = manifest is not None and manifest.get("profile") == profile
        plan = _Plan(entries=[], fingerprints={},
                     reuse_all_vectors=manifest is not None
                     and manifest.get("embedding_config") == self.embeddings.config_key())
        listed = set()
        for entry in entries:
            path = self.source_dir / entry.file
            if not rag_rules.is_license_indexable(entry.license):
                plan.license_skipped.append(entry.file)
                continue
            if not path.exists():
                logger.warning("원본 파일 없음 file=%s", entry.file)
                continue
            listed.add(entry.file)
            fingerprint = hashlib.sha256(path.read_bytes()).hexdigest() + ":" + entry.policy()
            plan.entries.append(entry)
            plan.fingerprints[entry.file] = fingerprint
            old = old_docs.get(entry.file)
            if full or not same_profile or old is None or old.get("fingerprint") != fingerprint:
                plan.changed.append(entry.file)
        plan.removed = sorted(name for name in old_docs if name not in listed)
        return plan

    # ───────── 세대 만들기 ─────────
    def _build(self, entries: list[SourceEntry], plan: _Plan, profile: str, proper_nouns: list[str],
               previous: Path | None, summary: IndexSummary) -> IndexSummary:
        old_chunks = self._previous_chunks(previous)
        chunks: list[dict[str, Any]] = []
        documents: dict[str, Any] = {}
        for entry in plan.entries:
            if entry.file in plan.changed or entry.file not in old_chunks:
                doc_chunks = self._process(entry)
            else:
                doc_chunks = old_chunks[entry.file]
            chunks.extend(doc_chunks)
            documents[entry.file] = {"fingerprint": plan.fingerprints[entry.file], "doc_type": entry.doc_type.value,
                                     "course_id": entry.course_id, "route_key": entry.route_key,
                                     "chunk_ids": [chunk["chunk_id"] for chunk in doc_chunks]}
        chunks = self._dedupe(chunks)
        vectors, embedded = self._vectors(chunks, previous, plan.reuse_all_vectors)
        tokenizer = RagTokenizer(proper_nouns)
        tokens = [tokenizer.tokenize(chunk["text"]) for chunk in chunks]
        manifest = {"pipeline": PIPELINE_VERSION, "profile": profile,
                    "embedding_config": self.embeddings.config_key(), "documents": documents,
                    "chunk_count": len(chunks)}
        generation = self.store.new_generation()
        try:
            self.store.write(generation, chunks, vectors, tokens, manifest, build_scope_map(plan.entries),
                             proper_nouns)
            errors = self.store.verify(generation, self.embeddings.dimension)
            if errors:
                raise AiRecommendError("RAG_INDEX_FAILED", "세대 검증 실패: " + ", ".join(errors), 500)
            self.store.publish(generation)
        except RagStoreError as error:
            self.store.discard(generation)
            raise AiRecommendError("RAG_INDEX_FAILED", str(error), 500) from error
        except AiRecommendError:
            self.store.discard(generation)
            raise
        summary.chunk_count = len(chunks)
        summary.embedded_count = embedded
        summary.published_generation = generation.name
        summary.changed_course_ids, summary.common_changed = self._affected(plan, previous)
        logger.info("RAG 세대 게시 generation=%s chunks=%d embedded=%d", generation.name, len(chunks), embedded)
        return summary

    def _process(self, entry: SourceEntry) -> list[dict[str, Any]]:
        """로드 → 정제 → 가명처리 → 1순위 경계 → 크기 분할. 예외: RagSourceError → RAG_INDEX_FAILED."""
        path = self.source_dir / entry.file
        try:
            if path.suffix.lower() == ".json":
                fields = entry.raw.get("fields") or JSON_FIELDS.get(entry.doc_type, [])
                sections = self._json_sections(entry, load_json_fields(path, list(fields)))
            else:
                pages = remove_headers_footers(load_pages(path))
                pages = [(number, pseudonymize(clean_text(text))) for number, text in pages]
                sections = split_sections(pages, HARD_BOUNDARIES[entry.doc_type])
        except RagSourceError as error:
            raise AiRecommendError("RAG_INDEX_FAILED", str(error), 500) from error
        doc_key = re.sub(r"[^0-9A-Za-z가-힣_-]+", "-", Path(entry.file).with_suffix("").as_posix()).strip("-")
        splitter = build_splitter(self.chunk_size, self.chunk_overlap)
        return chunk_sections(doc_key, sections, entry.base_metadata(), splitter)

    @staticmethod
    def _json_sections(entry: SourceEntry, fields: list[tuple[str, str]]) -> list[Section]:
        """JSON 서술 칸 = 1순위 경계. 길 소개는 칸 안 문단(빈 줄)도 1순위 경계."""
        sections: list[Section] = []
        for name, raw in fields:
            text = pseudonymize(clean_text(raw))
            parts = re.split(r"\n\s*\n", text) if entry.doc_type is DocType.ROUTE_INTRO else [text]
            sections.extend(Section(title=name, page=1, page_end=1, text=part.strip())
                            for part in parts if part.strip())
        return sections

    @staticmethod
    def _dedupe(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """같은 청크 ID(같은 문서 · 구간 · 본문)가 겹치면 하나만 남김."""
        seen: dict[str, dict[str, Any]] = {}
        for chunk in chunks:
            seen.setdefault(chunk["chunk_id"], chunk)
        return list(seen.values())

    def _previous_chunks(self, previous: Path | None) -> dict[str, list[dict[str, Any]]]:
        """이전 세대 청크를 원본 파일별로 묶음(바뀌지 않은 문서는 로드 ~ 청킹 생략)."""
        if previous is None:
            return {}
        grouped: dict[str, list[dict[str, Any]]] = {}
        for chunk in self.store.read_chunks(previous):
            grouped.setdefault(str(chunk["metadata"].get("source")), []).append(chunk)
        return grouped

    def _vectors(self, chunks: list[dict[str, Any]], previous: Path | None,
                 reuse: bool) -> tuple[list[list[float]], int]:
        """같은 text_hash 벡터는 이전 세대에서 재사용, 나머지만 임베딩(64개 묶음). 반환값: (벡터, 새로 임베딩한 수)."""
        known: dict[str, list[float]] = {}
        if previous is not None and reuse:
            stored = self.store.collection(previous).get(include=["embeddings", "metadatas"])
            for metadata, vector in zip(stored["metadatas"] or [], stored["embeddings"]
                                        if stored["embeddings"] is not None else [], strict=False):
                known[str(metadata.get("text_hash"))] = [float(value) for value in vector]
        missing = list(dict.fromkeys(chunk["metadata"]["text_hash"] for chunk in chunks
                                     if chunk["metadata"]["text_hash"] not in known))
        if missing:
            texts = {chunk["metadata"]["text_hash"]: chunk["text"] for chunk in chunks}
            try:
                fresh = self.embeddings.embed_documents([texts[text_hash] for text_hash in missing])
            except EmbeddingError as error:
                raise AiRecommendError("RAG_INDEX_FAILED", str(error), 500) from error
            known.update(zip(missing, fresh, strict=True))
        return [known[chunk["metadata"]["text_hash"]] for chunk in chunks], len(missing)

    def _affected(self, plan: _Plan, previous: Path | None) -> tuple[list[str], bool]:
        """근거가 바뀐 코스 번호 목록과 공통 안내 변경 여부(문장 작업 적재 범위)."""
        old_docs = self.store.read_json(previous, "manifest.json").get("documents", {}) if previous else {}
        by_file = {entry.file: entry for entry in plan.entries}
        route_courses: dict[str, set[str]] = {}
        for entry in plan.entries:
            if entry.course_id and entry.route_key:
                route_courses.setdefault(entry.route_key, set()).add(entry.course_id)
        courses: set[str] = set()
        common = False
        for name in [*plan.changed, *plan.removed]:
            updated = by_file.get(name)
            doc_type = updated.doc_type.value if updated else old_docs.get(name, {}).get("doc_type")
            course_id = updated.course_id if updated else old_docs.get(name, {}).get("course_id")
            route_key = updated.route_key if updated else old_docs.get(name, {}).get("route_key")
            if doc_type == DocType.SAFETY_GUIDE.value:
                common = True
            elif doc_type == DocType.ROUTE_INTRO.value and route_key:
                courses.update(route_courses.get(route_key, set()))
            elif course_id:
                courses.add(course_id)
        if previous is None or not plan.reuse_all_vectors:
            common = True  # 첫 세대 · 임베딩 설정 교체는 모든 조합의 근거 지문이 바뀜
        return sorted(courses), common
