"""RetentionPort 구현(보관 기간 지난 행 정리, DA-1 ~ DA-6)."""
from datetime import datetime, timedelta

from sqlalchemy import text

from app.application.models import RetentionPolicy
from app.application.ports import RetentionPort
from app.infrastructure.mariadb_unit_of_work import SessionFactory, to_db_time


def _month_floor(now: datetime, months: int) -> str:
    """now 기준 months개월 전의 연월(YYYY-MM). 이보다 앞선 달을 지움."""
    total = now.year * 12 + (now.month - 1) - months
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


class MariaDbRetentionRepository(RetentionPort):
    """표별 짧은 단독 트랜잭션으로 삭제함(긴 잠금 방지). 바깥 트랜잭션 안에서 부르지 않음."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def purge_expired(self, now: datetime, policy: RetentionPolicy) -> dict[str, int]:
        """기한 지난 행 삭제. 어느 지역 후보에도 없는 코스의 이유 문장 행도 정리함(DA-2)."""
        base = to_db_time(now)
        statements: dict[str, tuple[str, dict[str, datetime | str]]] = {
            "consent_withdrawal": ("DELETE FROM consent_withdrawal WHERE withdrawn_at < :t",
                                   {"t": base - timedelta(days=policy.consent_withdrawal_days)}),
            "llm_usage_monthly": ("DELETE FROM llm_usage_monthly WHERE month < :m",
                                  {"m": _month_floor(now, policy.llm_usage_months)}),
            "outbox_sent": ("DELETE FROM outbox WHERE status = 'SENT' AND sent_at < :t",
                            {"t": base - timedelta(days=policy.outbox_sent_days)}),
            "outbox_failed": ("DELETE FROM outbox WHERE status = 'FAILED' AND created_at < :t",
                              {"t": base - timedelta(days=policy.outbox_failed_days)}),
            "processed_event": ("DELETE FROM processed_event WHERE processed_at < :t",
                                {"t": base - timedelta(days=policy.processed_event_days)}),
            "reason_sentence": (("DELETE rs FROM reason_sentence rs LEFT JOIN course_candidate cc"
                                 " ON cc.course_id = rs.course_id WHERE cc.course_id IS NULL"), {}),
        }
        counts: dict[str, int] = {}
        for name, (sql, params) in statements.items():
            with self._session_factory() as conn:
                counts[name] = conn.execute(text(sql), params).rowcount or 0
        return counts
