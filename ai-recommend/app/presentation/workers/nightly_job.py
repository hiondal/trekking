"""NightlyJob: 매일 밤 1회 실행(이유 문장 밤 재시도 적재 · 보관 기간 정리)."""
import logging

from app.application.services.reason_sentence_service import ReasonSentenceService
from app.application.services.retention_cleanup_service import RetentionCleanupService

logger = logging.getLogger(__name__)


class NightlyJob:
    """두 작업은 서로 독립이라 한쪽이 실패해도 다른 쪽은 실행함. 실패가 있으면 종료 코드 1."""

    def __init__(self, sentence: ReasonSentenceService, retention: RetentionCleanupService) -> None:
        self.sentence = sentence
        self.retention = retention

    def run_sentence_retry(self) -> int:
        """만들기 실패 · 차단기 열림 · 비용 한도 틀 조합을 문장 작업으로 다시 넣음. 반환값: 넣은 수."""
        return self.sentence.enqueue_nightly_retries()

    def run_retention_cleanup(self) -> dict[str, int]:
        """보관 기간 지난 행 삭제. 반환값: 표별 삭제 건수."""
        return self.retention.purge()

    def run(self) -> tuple[dict[str, object], int]:
        """두 작업을 차례로 실행함. 반환값: (요약, 종료 코드)."""
        summary: dict[str, object] = {}
        exit_code = 0
        for name, task in (("sentence_retry_enqueued", self.run_sentence_retry),
                           ("retention_deleted", self.run_retention_cleanup)):
            try:
                summary[name] = task()
            except Exception as error:  # 한 작업 실패가 다른 작업을 막지 않게 함(원인은 로그)
                logger.exception("밤 작업 실패 task=%s", name)
                summary[name] = {"error": type(error).__name__}
                exit_code = 1
        return summary, exit_code
