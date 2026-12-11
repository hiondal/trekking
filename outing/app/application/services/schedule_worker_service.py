"""예약 작업자 한 바퀴: 만기 예약 종류별 처리 + 하루 한 번 밤 정리."""

import logging
from dataclasses import dataclass, field
from datetime import date

from app.application.ports import ClockPort
from app.application.services.record.record_services import SurveyService
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.application.services.walk.finish_services import InactivityCheckService
from app.application.services.walk.rest_services import UnconfirmedAlertService
from app.application.services.walk.withdrawal_services import LocationNightlyService, RetentionDeleteJobService
from app.domain.entities import kst_date

logger = logging.getLogger(__name__)


@dataclass
class ScheduleWorkerService:
    """예약 표(SKIP LOCKED)의 만기 작업을 종류별로 처리. 재시작해도 표에 남은 작업을 이어서 처리함."""

    alerts: UnconfirmedAlertService
    inactivity: InactivityCheckService
    surveys: SurveyService
    retention_jobs: RetentionDeleteJobService
    nightly: LocationNightlyService
    cleanup: RetentionCleanupService
    clock: ClockPort
    _last_nightly: date | None = field(default=None, init=False)

    def run_once(self, limit: int) -> dict[str, int]:
        """한 바퀴. 종류별 처리 수 반환."""
        counts = {
            "unconfirmed_alert": self.alerts.run_due(limit),
            "inactivity_ask": self.inactivity.ask_inactive(limit),
            "inactivity_stop": self.inactivity.stop_unresponsive(limit),
            "survey_reminder": self.surveys.remind_due(limit),
            "retention_delete": self.retention_jobs.run_due(limit),
        }
        today = kst_date(self.clock.now())
        if self._last_nightly != today:
            counts["nightly_deleted"] = self.nightly.run_once().get("deleted", 0)
            counts["cleanup_deleted"] = sum(self.cleanup.run_once().values())
            self._last_nightly = today
        return counts
