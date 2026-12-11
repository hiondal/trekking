"""BreakerStatePort 구현(llm_breaker_state 한 행 덮어쓰기 · 읽기)."""
from sqlalchemy import text

from app.application.models import SharedBreakerState
from app.application.ports import BreakerStatePort
from app.infrastructure.mariadb_unit_of_work import SessionFactory, from_db_time, to_db_time


class MariaDbBreakerStateRepository(BreakerStatePort):
    """차단기 키(예: groq)별 상태 1행. 작업자가 상태를 바꿀 때만 쓰므로 쓰기 빈도가 낮음."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def save(self, state: SharedBreakerState) -> None:
        """INSERT ... ON DUPLICATE KEY UPDATE로 덮어씀."""
        with self._session_factory() as conn:
            conn.execute(text(
                "INSERT INTO llm_breaker_state (breaker_key, state, failure_count, opened_at, open_until, reporter)"
                " VALUES (:k, :s, :f, :o, :u, :r)"
                " ON DUPLICATE KEY UPDATE state = VALUES(state), failure_count = VALUES(failure_count),"
                " opened_at = VALUES(opened_at), open_until = VALUES(open_until), reporter = VALUES(reporter)"),
                {"k": state.breaker_key, "s": state.state, "f": state.failure_count,
                 "o": to_db_time(state.opened_at) if state.opened_at else None,
                 "u": to_db_time(state.open_until) if state.open_until else None, "r": state.reporter[:100]})

    def load(self, breaker_key: str) -> SharedBreakerState | None:
        """저장 행(없으면 None)."""
        with self._session_factory() as conn:
            row = conn.execute(text("SELECT * FROM llm_breaker_state WHERE breaker_key = :k"),
                               {"k": breaker_key}).first()
        if row is None:
            return None
        return SharedBreakerState(breaker_key=row.breaker_key, state=row.state, failure_count=row.failure_count,
                                  opened_at=from_db_time(row.opened_at), open_until=from_db_time(row.open_until),
                                  reporter=row.reporter, updated_at=from_db_time(row.updated_at))
