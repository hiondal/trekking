"""살아 있음 · 준비 확인(바깥 서비스는 넣지 않음, H-10)."""

from dataclasses import dataclass

from app.application.models.walk import HealthResponse, ReadinessResponse
from app.application.ports import ClockPort, HealthProbePort, LocationQueuePort, SubscriptionQueuePort


@dataclass
class HealthService:
    """outing_db · 위치 대기열 · 구독 대기열만 확인."""

    database: HealthProbePort
    location_queue: LocationQueuePort
    subscription_queue: SubscriptionQueuePort
    clock: ClockPort
    service_name: str
    version: str

    def health(self) -> HealthResponse:
        """프로세스 응답 가능 여부만."""
        return HealthResponse(service=self.service_name, version=self.version, checked_at=self.clock.now())

    def readiness(self) -> ReadinessResponse:
        """연결 하나라도 실패하면 NOT_READY."""
        checks = {
            "database": "UP" if self.database.ping() else "DOWN",
            "location_queue": "UP" if self.location_queue.ping() else "DOWN",
            "subscription_queue": "UP" if self.subscription_queue.ping() else "DOWN",
        }
        status = "READY" if all(v == "UP" for v in checks.values()) else "NOT_READY"
        return ReadinessResponse(status=status, checks=checks, checked_at=self.clock.now())  # type: ignore[arg-type]
