"""LlmUsagePort 구현(llm_usage_monthly 월 누적)."""
from sqlalchemy import text

from app.application.models import LlmUsageSnapshot, TokenUsage
from app.application.ports import LlmUsagePort
from app.infrastructure.mariadb_unit_of_work import SessionFactory


class MariaDbLlmUsageRepository(LlmUsagePort):
    """월별 호출 수 · 토큰 · 비용 · 지연을 한 문장 INSERT ... ON DUPLICATE KEY UPDATE로 누적함
    (행 잠금으로 작업자 여러 개가 동시에 누적해도 안전)."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def get_usage(self, month: str) -> LlmUsageSnapshot:
        """그 달 누적값. 행이 없으면 0으로 채운 값."""
        with self._session_factory() as conn:
            row = conn.execute(text("SELECT * FROM llm_usage_monthly WHERE month = :m"), {"m": month}).first()
        if row is None:
            return LlmUsageSnapshot(month=month)
        return LlmUsageSnapshot(
            month=month, call_count=row.call_count, prompt_tokens=row.prompt_tokens,
            completion_tokens=row.completion_tokens, cost_usd=float(row.cost_usd), latency_avg_ms=row.latency_avg_ms,
            latency_p95_ms=row.latency_p95_ms, request_count=row.request_count, reuse_count=row.reuse_count)

    def add_call(self, month: str, token_usage: TokenUsage | None, cost_usd: float, latency_ms: int,
                 call_count: int) -> LlmUsageSnapshot:
        """호출 사용량을 누적하고 누적 후 값을 반환함.

        MariaDB는 ON DUPLICATE KEY UPDATE 대입을 왼쪽부터 처리하고 뒤 대입은 바뀐 값을 보므로,
        평균 · p95를 call_count 갱신보다 먼저 계산함. p95는 표본을 두지 않는 근사(새 값이 크면 그 값으로 올리고,
        작으면 차이의 1/20만큼 내림)임.
        """
        prompt = token_usage.prompt_tokens if token_usage else 0
        completion = token_usage.completion_tokens if token_usage else 0
        per_call = latency_ms // max(1, call_count)
        with self._session_factory() as conn:
            conn.execute(text(
                "INSERT INTO llm_usage_monthly (month, call_count, prompt_tokens, completion_tokens, cost_usd,"
                " latency_avg_ms, latency_p95_ms) VALUES (:m, :n, :p, :c, :cost, :lat, :lat)"
                " ON DUPLICATE KEY UPDATE"
                " latency_p95_ms = IF(VALUES(latency_p95_ms) >= latency_p95_ms, VALUES(latency_p95_ms),"
                "   latency_p95_ms - FLOOR((latency_p95_ms - VALUES(latency_p95_ms)) / 20)),"
                " latency_avg_ms = FLOOR((latency_avg_ms * call_count + VALUES(latency_avg_ms) * VALUES(call_count))"
                "   / (call_count + VALUES(call_count))),"
                " call_count = call_count + VALUES(call_count),"
                " prompt_tokens = prompt_tokens + VALUES(prompt_tokens),"
                " completion_tokens = completion_tokens + VALUES(completion_tokens),"
                " cost_usd = cost_usd + VALUES(cost_usd)"),
                {"m": month, "n": call_count, "p": prompt, "c": completion, "cost": round(cost_usd, 6),
                 "lat": per_call})
        return self.get_usage(month)

    def record_request(self, month: str, reused: bool) -> None:
        """문장 만들기 요청 1건(재사용 적중이면 reuse_count도 + 1)."""
        with self._session_factory() as conn:
            conn.execute(text(
                "INSERT INTO llm_usage_monthly (month, request_count, reuse_count) VALUES (:m, 1, :r)"
                " ON DUPLICATE KEY UPDATE request_count = request_count + 1, reuse_count = reuse_count + VALUES(reuse_count)"),
                {"m": month, "r": 1 if reused else 0})
