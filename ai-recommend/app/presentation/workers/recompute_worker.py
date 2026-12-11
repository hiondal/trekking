"""RecomputeWorker: 재계산 대기열 작업(부부 순위 · 이유 문장)을 해당 서비스에 넘김."""
import logging

from app.application.models import HandleOutcome, RecomputeJob, RecomputeJobType
from app.application.services.ranking_service import RankingService
from app.application.services.reason_sentence_service import ReasonSentenceService

logger = logging.getLogger(__name__)


class RecomputeWorker:
    """작업 종류로 갈라 처리함. 결과(반영 · 재사용 · 입력 없음)는 모두 ack, 예외만 재전달."""

    def __init__(self, ranking: RankingService, sentence: ReasonSentenceService) -> None:
        self.ranking = ranking
        self.sentence = sentence

    def handle(self, job: RecomputeJob) -> bool:
        """작업 1건 처리. 반환값: ack 여부(늘 True, 실패는 예외로 알림)."""
        if job.job_type is RecomputeJobType.COUPLE_RECOMPUTE:
            outcome: HandleOutcome = self.ranking.compute(job)
        else:
            outcome = self.sentence.generate(job)
        logger.info("작업 처리 job_type=%s outcome=%s", job.job_type.value, outcome.value)
        return True
