"""RAG 색인 세대 저장소(Chroma · BM25 · chunks.jsonl · manifest · scope_map)와 활성 포인터.

세대 = 같은 시점의 벡터 · BM25 · 청크 본문 · 사전 · manifest를 묶은 폴더. 게시 = 포인터 교체(os.replace 원자적).
S3 버킷을 주면(ADR-010, EXT-17) 세대 파일을 먼저 올리고 포인터 객체를 마지막에 바꿈. 작업자는 포인터가 바뀌면
세대를 파드 로컬 폴더로 내려받아 단독으로 엶(공유 파일 시스템에서 Chroma를 여럿이 여는 위험 회피).
"""
import json
import logging
import os
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import bm25s
import chromadb
from botocore.exceptions import BotoCoreError, ClientError
from chromadb.api.collection_configuration import CreateHNSWConfiguration
from chromadb.config import Settings as ChromaSettings

logger = logging.getLogger(__name__)

COLLECTION = "chunks"
HNSW: CreateHNSWConfiguration = {"space": "cosine", "ef_construction": 200, "ef_search": 100, "max_neighbors": 16}
POINTER = "active_generation.json"
GENERATIONS = "generations"
_CHROMA_SETTINGS = ChromaSettings(anonymized_telemetry=False, allow_reset=False)

ClientFactory = Callable[[str], Any]


class RagStoreError(Exception):
    """세대 게시 · 내려받기 실패(포인터는 이전 세대 유지)."""


class RagStore:
    """로컬 세대 폴더 + (선택) S3 세대 게시. 읽기 쪽은 sync_active()로 활성 세대를 로컬에 맞춘 뒤 엶."""

    def __init__(self, index_dir: str, keep: int, bucket: str | None = None, prefix: str = "rag-index",
                 client_factory: ClientFactory | None = None) -> None:
        self.root = Path(index_dir)
        self.pointer = self.root / POINTER
        self.keep = max(1, keep)
        self._bucket = bucket
        self._prefix = prefix.strip("/")
        self._client_factory = client_factory
        if bucket and client_factory is None:
            raise ValueError("S3 버킷을 쓰려면 client_factory가 필요함")

    # ───────── 로컬 세대 ─────────
    def active(self) -> Path | None:
        """로컬 포인터가 가리키는 세대 폴더(없으면 None)."""
        if not self.pointer.exists():
            return None
        name = json.loads(self.pointer.read_text(encoding="utf-8"))["generation"]
        path = self.root / GENERATIONS / name
        return path if path.exists() else None

    def new_generation(self) -> Path:
        """새 세대 폴더(이름 = g-UTC시각, rag_generation 칸 40자 안)."""
        path = self.root / GENERATIONS / datetime.now(UTC).strftime("g-%Y%m%d-%H%M%S-%f")
        path.mkdir(parents=True)
        return path

    @staticmethod
    def collection(generation: Path) -> Any:
        """세대의 Chroma 컬렉션(코사인 HNSW). 컬렉션에 임베딩 함수를 두지 않음(미리 계산한 벡터 사용)."""
        client = chromadb.PersistentClient(path=str(generation / "chroma"), settings=_CHROMA_SETTINGS)
        return client.get_or_create_collection(COLLECTION, configuration={"hnsw": HNSW}, embedding_function=None)

    @staticmethod
    def read_chunks(generation: Path) -> list[dict[str, Any]]:
        """chunks.jsonl 전체."""
        with open(generation / "chunks.jsonl", encoding="utf-8") as file:
            return [json.loads(line) for line in file if line.strip()]

    @staticmethod
    def read_json(generation: Path, name: str) -> Any:
        """세대 폴더의 JSON 파일(manifest.json · scope_map.json · dictionary.json)."""
        return json.loads((generation / name).read_text(encoding="utf-8"))

    def write(self, generation: Path, chunks: list[dict[str, Any]], vectors: list[list[float]],
              tokens: list[list[str]], manifest: dict[str, Any], scope_map: dict[str, list[str]],
              proper_nouns: list[str]) -> None:
        """같은 청크 집합으로 벡터 · BM25 · 본문 · manifest · 범위 표 · 사전을 저장함."""
        collection = self.collection(generation)
        for start in range(0, len(chunks), 64):
            batch = chunks[start:start + 64]
            collection.upsert(
                ids=[chunk["chunk_id"] for chunk in batch],
                documents=[chunk["text"] for chunk in batch],
                embeddings=vectors[start:start + 64],
                metadatas=[{key: value for key, value in chunk["metadata"].items() if value is not None}
                           for chunk in batch])
        bm25 = bm25s.BM25(method="lucene", k1=1.5, b=0.75)
        bm25.index(tokens, show_progress=False)
        bm25.save(str(generation / "bm25"))
        with open(generation / "chunks.jsonl", "w", encoding="utf-8") as file:
            file.writelines(json.dumps(chunk, ensure_ascii=False) + "\n" for chunk in chunks)
        for name, data in (("manifest.json", manifest), ("scope_map.json", scope_map),
                           ("dictionary.json", {"proper_nouns": proper_nouns})):
            (generation / name).write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str),
                                           encoding="utf-8")

    def verify(self, generation: Path, expected_dim: int) -> list[str]:
        """벡터 ID = chunks.jsonl, BM25 문서 수 = 청크 수, 차원 일치, 청크 1개 이상인지 확인함."""
        ids = [chunk["chunk_id"] for chunk in self.read_chunks(generation)]
        stored = self.collection(generation).get(include=["embeddings"])
        bm25 = bm25s.BM25.load(str(generation / "bm25"))
        errors = []
        if not ids:
            errors.append("청크 0개")
        if set(stored["ids"]) != set(ids) or len(ids) != len(set(ids)):
            errors.append("벡터 ID와 청크 목록 불일치")
        if bm25.scores["num_docs"] != len(ids):
            errors.append("BM25 문서 수와 청크 수 불일치")
        embeddings = stored["embeddings"]
        if embeddings is not None and len(embeddings) and len(embeddings[0]) != expected_dim:
            errors.append("벡터 차원 불일치")
        return errors

    def discard(self, generation: Path) -> None:
        """검증 · 게시 실패 세대 폴더를 지움(포인터는 건드리지 않음)."""
        shutil.rmtree(generation, ignore_errors=True)

    def publish(self, generation: Path) -> None:
        """S3에 세대를 올린 뒤(설정 시) 포인터를 바꾸고, 보관 개수를 넘는 옛 세대를 지움.

        예외: S3 업로드 실패면 RagStoreError(로컬 · 원격 포인터 모두 이전 세대 유지).
        """
        if self._bucket:
            self._upload_generation(generation)
            self._put_remote_pointer(generation.name)
        self._write_local_pointer(generation.name)
        self._prune_local()
        if self._bucket:
            self._prune_remote()

    def ensure_remote(self, generation: Path) -> bool:
        """S3를 쓰는데 원격 포인터가 없으면(저장소 초기화 · 버킷 재생성) 로컬 활성 세대를 다시 올림.

        반환값: 다시 올렸으면 True. 임베딩은 다시 하지 않음(이미 검증된 세대 폴더를 그대로 올림).
        예외: S3 읽기 · 업로드 실패면 RagStoreError.
        """
        if not self._bucket or self._read_remote_pointer() is not None:
            return False
        self._upload_generation(generation)
        self._put_remote_pointer(generation.name)
        return True

    # ───────── 읽기 쪽 동기화 ─────────
    def sync_active(self) -> Path | None:
        """활성 세대를 로컬에 맞춤. S3를 쓰면 원격 포인터를 읽어 없으면 내려받고 로컬 포인터를 바꿈.

        반환값: 열 세대 폴더(게시 세대가 없으면 None).
        예외: S3 읽기 실패면 RagStoreError.
        """
        if not self._bucket:
            return self.active()
        name = self._read_remote_pointer()
        if name is None:
            return None
        local = self.root / GENERATIONS / name
        if not local.exists():
            self._download_generation(name, local)
        current = self.active()
        if current is None or current.name != name:
            self._write_local_pointer(name)
            self._prune_local()
        return local

    # ───────── 내부 ─────────
    def _write_local_pointer(self, name: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        temp = self.pointer.with_suffix(".tmp")
        temp.write_text(json.dumps({"generation": name, "published_at": datetime.now(UTC).isoformat()}),
                        encoding="utf-8")
        os.replace(temp, self.pointer)

    def _prune_local(self) -> None:
        base = self.root / GENERATIONS
        if not base.exists():
            return
        active = self.active()
        generations = sorted(path for path in base.iterdir() if path.is_dir() and path.name.startswith("g-"))
        for old in generations[:-self.keep]:
            if active is None or old != active:
                shutil.rmtree(old, ignore_errors=True)

    def _s3(self) -> Any:
        assert self._client_factory is not None
        return self._client_factory("s3")

    def _key(self, *parts: str) -> str:
        return "/".join([self._prefix, *parts])

    def _upload_generation(self, generation: Path) -> None:
        try:
            s3 = self._s3()
            for path in sorted(generation.rglob("*")):
                if path.is_file():
                    relative = path.relative_to(generation).as_posix()
                    s3.upload_file(str(path), self._bucket, self._key(GENERATIONS, generation.name, relative))
        except (BotoCoreError, ClientError, OSError) as error:
            raise RagStoreError(f"세대 업로드 실패: {type(error).__name__}") from error

    def _put_remote_pointer(self, name: str) -> None:
        body = json.dumps({"generation": name, "published_at": datetime.now(UTC).isoformat()})
        try:
            self._s3().put_object(Bucket=self._bucket, Key=self._key(POINTER), Body=body.encode("utf-8"),
                                  ContentType="application/json")
        except (BotoCoreError, ClientError) as error:
            raise RagStoreError(f"원격 포인터 쓰기 실패: {type(error).__name__}") from error

    def _read_remote_pointer(self) -> str | None:
        try:
            response = self._s3().get_object(Bucket=self._bucket, Key=self._key(POINTER))
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise RagStoreError(f"원격 포인터 읽기 실패: {type(error).__name__}") from error
        except BotoCoreError as error:
            raise RagStoreError(f"원격 포인터 읽기 실패: {type(error).__name__}") from error
        return str(json.loads(response["Body"].read())["generation"])

    def _list_remote(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self._s3().get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            keys.extend(item["Key"] for item in page.get("Contents", []))
        return keys

    def _download_generation(self, name: str, local: Path) -> None:
        """세대 파일을 임시 폴더에 모두 받은 뒤 이름 바꾸기로 한 번에 드러냄(반쯤 받은 세대를 열지 않음)."""
        partial = self.root / GENERATIONS / f".{name}.partial"
        shutil.rmtree(partial, ignore_errors=True)
        prefix = self._key(GENERATIONS, name) + "/"
        try:
            keys = self._list_remote(prefix)
            if not keys:
                raise RagStoreError(f"원격 세대 파일 없음: {name}")
            s3 = self._s3()
            for key in keys:
                target = partial / key[len(prefix):]
                target.parent.mkdir(parents=True, exist_ok=True)
                s3.download_file(self._bucket, key, str(target))
            os.replace(partial, local)
        except (BotoCoreError, ClientError, OSError) as error:
            shutil.rmtree(partial, ignore_errors=True)
            raise RagStoreError(f"세대 내려받기 실패: {type(error).__name__}") from error
        logger.info("RAG 세대 내려받음 generation=%s files=%d", name, len(keys))

    def _prune_remote(self) -> None:
        try:
            prefix = self._key(GENERATIONS) + "/"
            keys = self._list_remote(prefix)
            names = sorted({key[len(prefix):].split("/", 1)[0] for key in keys})
            old = set(names[:-self.keep])
            stale = [{"Key": key} for key in keys if key[len(prefix):].split("/", 1)[0] in old]
            for start in range(0, len(stale), 1000):
                self._s3().delete_objects(Bucket=self._bucket, Delete={"Objects": stale[start:start + 1000]})
        except (BotoCoreError, ClientError) as error:
            logger.warning("원격 옛 세대 정리 실패(다음 게시 때 다시 정리): %s", type(error).__name__)
