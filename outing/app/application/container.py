"""서비스 묶음(API용 · 작업자용). bootstrap이 만들고, 진입점(presentation)은 이 묶음만 앎."""

from dataclasses import dataclass

from app.application.ports import ConfigPort
from app.application.services.auth_service import AuthService
from app.application.services.cheerpoint_services import CheerQueryService, CheerSendService
from app.application.services.event_relay_service import EventRelayService, InnerEventDispatcher
from app.application.services.health_service import HealthService
from app.application.services.queue_consumers import LocationQueueConsumer, SubscriptionConsumer
from app.application.services.record.memory_query_service import MemoryQueryService
from app.application.services.record.record_services import (
    CourseLikeService,
    PhotoService,
    RecordQueryService,
    ReviewService,
    SurveyService,
)
from app.application.services.schedule_worker_service import ScheduleWorkerService
from app.application.services.walk.finish_services import InactivityCheckService, WalkFinishService
from app.application.services.walk.location_services import (
    LocationIngestService,
    LocationNoticeService,
    LocationPauseService,
    MemoryMapConsentService,
)
from app.application.services.walk.notification_services import NotificationFeedService, PushDispatchService
from app.application.services.walk.rest_services import RestAlertService, RestService, RestSignalService
from app.application.services.walk.walk_start_service import WalkStartService
from app.application.services.walk.withdrawal_services import AdminLocationService


@dataclass(frozen=True)
class ServiceContainer:
    """API 요청이 쓰는 유스케이스 묶음."""

    auth: AuthService
    health: HealthService
    walk_start: WalkStartService
    notifications: NotificationFeedService
    location_ingest: LocationIngestService
    location_pause: LocationPauseService
    location_notice: LocationNoticeService
    memory_map: MemoryMapConsentService
    rest_alert: RestAlertService
    rest_signal: RestSignalService
    rest: RestService
    inactivity: InactivityCheckService
    finish: WalkFinishService
    record_query: RecordQueryService
    review: ReviewService
    photo: PhotoService
    survey: SurveyService
    like: CourseLikeService
    memory_query: MemoryQueryService
    cheer_query: CheerQueryService
    cheer_send: CheerSendService
    admin_location: AdminLocationService


@dataclass(frozen=True)
class WorkerContainer:
    """작업자가 쓰는 유스케이스 묶음(위치 대기열 · E-2 · 아웃박스 · 안쪽 사건 · 예약)."""

    location_consumer: LocationQueueConsumer
    subscription_consumer: SubscriptionConsumer
    event_relay: EventRelayService
    push_dispatch: PushDispatchService
    inner_dispatcher: InnerEventDispatcher
    schedule: ScheduleWorkerService
    config: ConfigPort
