"""통합: RAG 세대를 S3(moto)에 게시하고 다른 파드(다른 로컬 폴더)가 내려받아 같은 결과로 검색하는지 확인."""
import shutil
import uuid

import pytest

from app.domain.entities import RagQuery
from app.infrastructure.rag_indexer import RagIndexer
from app.infrastructure.rag_retriever import RagRetriever
from app.infrastructure.rag_store import RagStore
from tests.fakes import FakeEmbeddings
from tests.unit.infrastructure.conftest import COURSE_A, FIXTURES


@pytest.fixture
def bucket(infra):
    s3 = infra["factory"]("s3")
    name = f"ai-it-rag-{uuid.uuid4().hex[:8]}"
    s3.create_bucket(Bucket=name, CreateBucketConfiguration={"LocationConstraint": infra["settings"].aws_region})
    yield name
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=name):
        for item in page.get("Contents", []):
            s3.delete_object(Bucket=name, Key=item["Key"])
    s3.delete_bucket(Bucket=name)


def test_publish_to_s3_and_sync_to_another_pod(infra, bucket, tmp_path):
    source = tmp_path / "rag-source"
    shutil.copytree(FIXTURES, source)
    embeddings = FakeEmbeddings()
    writer = RagStore(str(tmp_path / "pod-a"), keep=3, bucket=bucket, prefix="rag-index",
                      client_factory=infra["factory"])
    summary = RagIndexer(str(source), writer, embeddings, 512, 128).index_all(full=False, dry_run=False)
    reader = RagStore(str(tmp_path / "pod-b"), keep=3, bucket=bucket, prefix="rag-index",
                      client_factory=infra["factory"])
    assert reader.active() is None
    synced = reader.sync_active()
    assert synced is not None and reader.active().name == summary.published_generation
    assert reader.verify(reader.active(), embeddings.dimension) == []
    query = RagQuery(course_id=COURSE_A, text="겨울 추운 날 쉼터 간격 짧은 길")
    hits_a = RagRetriever(writer, embeddings, 5, 4, 0.6, 0.4).retrieve(query)
    hits_b = RagRetriever(reader, embeddings, 5, 4, 0.6, 0.4).retrieve(query)
    assert [hit.chunk_id for hit in hits_a] == [hit.chunk_id for hit in hits_b]
    assert reader.sync_active() == synced  # 같은 세대면 다시 받지 않음


def test_no_op_index_republishes_when_remote_pointer_is_gone(infra, bucket, tmp_path):
    """moto 재기동 · 버킷 재생성으로 원격이 비면, 변경 없는 색인 실행이 임베딩 없이 로컬 활성 세대를 다시 올림."""
    source = tmp_path / "rag-source"
    shutil.copytree(FIXTURES, source)
    embeddings = FakeEmbeddings()
    store = RagStore(str(tmp_path / "pod-a"), keep=3, bucket=bucket, prefix="rag-index",
                     client_factory=infra["factory"])
    first = RagIndexer(str(source), store, embeddings, 512, 128).index_all(full=False, dry_run=False)
    s3 = infra["factory"]("s3")
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for item in page.get("Contents", []):
            s3.delete_object(Bucket=bucket, Key=item["Key"])
    embedded_before = len(embeddings.embedded_texts)
    again = RagIndexer(str(source), store, embeddings, 512, 128).index_all(full=False, dry_run=False)
    assert again.published_generation == first.published_generation and len(embeddings.embedded_texts) == embedded_before
    reader = RagStore(str(tmp_path / "pod-b"), keep=3, bucket=bucket, prefix="rag-index",
                      client_factory=infra["factory"])
    assert reader.sync_active().name == first.published_generation
    assert RagIndexer(str(source), store, embeddings, 512, 128).index_all(False, False).published_generation is None
