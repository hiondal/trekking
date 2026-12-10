"""RAG 색인 배치 흐름(색인 · 게시 → 근거가 바뀐 코스의 문장 작업 넣기)."""
from app.application.models import IndexSummary, RecomputeJob, RecomputeJobType
from app.application.ports import ClockPort, DocumentIndexerPort, RecomputeQueuePort, SentenceRepositoryPort


class RagIndexService:
    """색인은 DocumentIndexerPort에 맡기고, 새 세대가 게시되면 영향 받은 조합 키를 문장 작업으로 넣음.

    근거가 그대로인 키는 작업자가 입력 지문으로 재사용 판정하므로 LLM 비용이 생기지 않음.
    """

    def __init__(self, indexer: DocumentIndexerPort, sentence_repo: SentenceRepositoryPort,
                 queue: RecomputeQueuePort, clock: ClockPort) -> None:
        self.indexer = indexer
        self.sentence_repo = sentence_repo
        self.queue = queue
        self.clock = clock

    def run(self, full: bool, dry_run: bool) -> IndexSummary:
        """색인을 실행하고 게시됐으면 문장 작업을 넣음.

        예외: 색인 실패는 AiRecommendError(RAG_INDEX_FAILED, 500), 포인터는 이전 세대 유지.
        """
        summary = self.indexer.index_all(full=full, dry_run=dry_run)
        if summary.published_generation is not None and not dry_run:
            summary.enqueued_jobs = self._enqueue_refresh(summary)
        return summary

    def _enqueue_refresh(self, summary: IndexSummary) -> int:
        """바뀐 코스(공통 안전 안내가 바뀌었으면 전체)의 조합 키를 작업으로 넣음."""
        if not summary.common_changed and not summary.changed_course_ids:
            return 0
        keys = self.sentence_repo.find_keys_for_rag_refresh(summary.changed_course_ids, summary.common_changed)
        for key in keys:
            self.queue.enqueue(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
        return len(keys)
