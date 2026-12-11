"""운영 창구 서비스: 살아 있음 · 준비 확인, 표준 보관 기간 정리."""

from __future__ import annotations

from app.application.models.api import HealthResponse, ReadinessResponse
from app.application.models.records import CleanupResult
from app.application.ports import (
    ClockPort,
    ConfigPort,
    DatabaseHealthPort,
    MessageSourcePort,
    RetentionPort,
    UnitOfWorkPort,
)
from app.application.services.policy import load_policy


class OpsService:
    """/health · /ready 응답과 보관 기간 정리를 맡음. 바깥 서비스(공공데이터 · LLM)는 준비 확인에 넣지 않음."""

    def __init__(
        self,
        database: DatabaseHealthPort,
        queue: MessageSourcePort,
        retention: RetentionPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
        service_name: str,
        version: str,
    ):
        self._database, self._queue, self._retention = database, queue, retention
        self._uow, self._clock, self._config = uow, clock, config
        self._service_name, self._version = service_name, version

    def health(self) -> HealthResponse:
        """프로세스가 응답할 수 있는지만 알림(DB · 대기열 확인 없음)."""
        return HealthResponse(service=self._service_name, version=self._version, checked_at=self._clock.now())

    def readiness(self) -> ReadinessResponse:
        """course_db와 구독 대기열 연결을 확인함. 하나라도 실패면 NOT_READY."""
        checks = {
            "database": "UP" if self._database.is_reachable() else "DOWN",
            "subscription_queue": "UP" if self._queue.is_reachable() else "DOWN",
        }
        status = "READY" if all(v == "UP" for v in checks.values()) else "NOT_READY"
        return ReadinessResponse(status=status, checks=checks, checked_at=self._clock.now())

    def cleanup(self) -> CleanupResult:
        """표준 보관 기간(설정 retention_days)이 지난 행을 지움."""
        policy = load_policy(self._config)
        with self._uow.transaction():
            return self._retention.cleanup(policy.retention, self._clock.now())
