"""나들이 서비스 조립 지점. 설정 로딩 → 구현체 생성 → 서비스 조립을 이곳에서만 수행함(구현체를 만드는 유일한 곳)."""

import logging
from dataclasses import dataclass

import boto3
import httpx
from sqlalchemy import Engine

from app.application.container import ServiceContainer, WorkerContainer
from app.application.models import ApiConfig
from app.application.models.events import PHOTO_POSTED, REST_STARTED, REVIEW_POSTED, WALK_ENDED, WALK_STOPPED
from app.application.ports import ChildLinkKeyStatusPort, ClockPort, CourseClientPort, MemberClientPort, PushPort
from app.application.services.auth_service import AuthService
from app.application.services.cheerpoint_services import (
    CheerOpenService,
    CheerQueryService,
    CheerSendService,
    PointAccrualService,
)
from app.application.services.event_relay_service import EventRelayService, InnerEventDispatcher
from app.application.services.health_service import HealthService
from app.application.services.queue_consumers import LocationQueueConsumer, SubscriptionConsumer
from app.application.services.record.memory_query_service import MemoryQueryService
from app.application.services.record.record_services import (
    CourseLikeService,
    PhotoService,
    RecordQueryService,
    RecordSaveService,
    ReviewService,
    SurveyService,
)
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.application.services.schedule_worker_service import ScheduleWorkerService
from app.application.services.walk.finish_services import InactivityCheckService, OutingCloser, WalkFinishService
from app.application.services.walk.location_services import (
    LocationIngestService,
    LocationNoticeService,
    LocationPauseService,
    LocationRetentionService,
    LocationSaveService,
    MemoryMapConsentService,
    SeparationCorrectionService,
)
from app.application.services.walk.notification_services import NotificationFeedService, PushDispatchService
from app.application.services.walk.rest_services import (
    RestAlertService,
    RestService,
    RestSignalService,
    UnconfirmedAlertService,
)
from app.application.services.walk.walk_start_service import WalkStartService
from app.application.services.walk.withdrawal_services import (
    AdminLocationService,
    ConsentWithdrawnHandler,
    LocationNightlyService,
    LocationWithdrawalService,
    RetentionDeleteJobService,
)
from app.infrastructure.cheerpoint.mariadb_cheer_repository import MariaDbCheerRepository
from app.infrastructure.cheerpoint.mariadb_point_ledger import MariaDbPointLedger
from app.infrastructure.circuit_breaker import CircuitBreaker
from app.infrastructure.config_store_reader import ConfigStoreReader
from app.infrastructure.http_clients import HttpCourseClient, HttpMemberClient
from app.infrastructure.jwt_token_verifier import JwtTokenVerifier
from app.infrastructure.mariadb_outbox_repository import MariaDbOutboxRepository
from app.infrastructure.mariadb_processed_event_repository import MariaDbProcessedEventRepository
from app.infrastructure.mariadb_retention_repository import MariaDbRetentionRepository
from app.infrastructure.mariadb_unit_of_work import MariaDbHealthProbe, MariaDbUnitOfWork, create_mariadb_engine
from app.infrastructure.push_gateways import FcmPushGateway, WebFeedPushGateway
from app.infrastructure.record.mariadb_record_repository import MariaDbRecordRepository
from app.infrastructure.s3_photo_storage import S3PhotoStorage
from app.infrastructure.service_token import ServiceTokenIssuer
from app.infrastructure.settings import Settings, load_api_settings, load_server_settings, load_settings
from app.infrastructure.sns_event_publisher import SnsEventPublisher
from app.infrastructure.sqs_queues import SqsLocationQueue, SqsSubscriptionQueue
from app.infrastructure.system_clock import SystemClock
from app.infrastructure.walk.encrypted_location_store import AesGcmLocationCipher, EncryptedLocationStore
from app.infrastructure.walk.mariadb_alert_repository import MariaDbAlertRepository
from app.infrastructure.walk.mariadb_audit_logs import MariaDbAdminActionLog, MariaDbLocationAuditLog
from app.infrastructure.walk.mariadb_outing_repository import MariaDbOutingRepository
from app.infrastructure.walk.mariadb_schedule_table import MariaDbScheduleTable

logger = logging.getLogger(__name__)


def load_api_config() -> ApiConfig:
    """API 진입점 설정(CORS · 로그 레벨 · 인증 방식)을 읽어 application DTO로 변환함."""
    settings = load_api_settings()
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    return ApiConfig(cors_allowed_origins=origins, log_level=settings.log_level, auth_mode=settings.auth_mode)


def load_server_address() -> tuple[str, int]:
    """API 서버 대기 주소(호스트, 포트)를 환경변수에서 읽어 반환함."""
    server = load_server_settings()
    return server.app_host, server.app_port


@dataclass(frozen=True)
class Assembly:
    """한 번 조립한 결과(API 묶음 · 작업자 묶음 · 닫을 엔진)."""

    api: ServiceContainer
    workers: WorkerContainer
    engines: tuple[Engine, ...]


def create_service() -> ServiceContainer:
    """API 서비스 묶음 조립."""
    return assemble(load_settings()).api


def create_workers() -> WorkerContainer:
    """작업자 서비스 묶음 조립."""
    return assemble(load_settings()).workers


def _push_gateway(settings: Settings, client: httpx.Client) -> PushPort:
    """PUSH_MODE에 맞는 푸시 구현. fcm은 서비스 계정 JSON 경로가 있어야 함."""
    if settings.push_mode == "fcm":
        return FcmPushGateway(
            settings.google_application_credentials,
            settings.fcm_base_url,
            client,
            CircuitBreaker(settings.circuit_failure_threshold, settings.circuit_reset_seconds),
        )
    return WebFeedPushGateway()


@dataclass(frozen=True)
class Overrides:
    """시험용 교체 지점(운영은 비워 둠): 시계 · 바깥 서비스 호출 · 푸시."""

    clock: ClockPort | None = None
    course_client: CourseClientPort | None = None
    member_client: MemberClientPort | None = None
    key_status: ChildLinkKeyStatusPort | None = None
    push: PushPort | None = None


def assemble(settings: Settings, overrides: Overrides | None = None) -> Assembly:
    """구현체를 만들고 서비스를 엮음. overrides의 값이 있으면 그 구현으로 바꿈(시험)."""
    overrides = overrides or Overrides()
    db = create_mariadb_engine(
        settings.db_host,
        settings.db_port,
        settings.db_name,
        settings.db_user,
        settings.db_password.get_secret_value(),
        settings.db_pool_size,
    )
    location_db = create_mariadb_engine(
        settings.db_host,
        settings.db_port,
        settings.db_name,
        settings.location_db_user,
        settings.location_db_password.get_secret_value(),
        settings.db_pool_size,
    )
    uow = MariaDbUnitOfWork(db)
    clock = overrides.clock or SystemClock()
    config = ConfigStoreReader(uow, settings.config_cache_ttl_seconds)

    aws = {"region_name": settings.aws_region, "endpoint_url": settings.aws_endpoint_url}
    sqs, sns, s3 = boto3.client("sqs", **aws), boto3.client("sns", **aws), boto3.client("s3", **aws)
    location_queue = SqsLocationQueue(sqs, settings.location_queue_url)
    subscription_queue = SqsSubscriptionQueue(sqs, settings.subscription_queue_url)
    publisher = SnsEventPublisher(sns, settings.event_topic_arn)
    storage = S3PhotoStorage(s3, settings.photo_bucket, settings.photo_key_prefix)

    tokens = ServiceTokenIssuer(
        settings.internal_service_token.get_secret_value(),
        settings.service_token_subject,
        settings.service_token_ttl_seconds,
        settings.service_token_algorithm,
    )
    call_client = httpx.Client(timeout=settings.sync_call_timeout_seconds)
    course_client = overrides.course_client or HttpCourseClient(
        settings.course_service_url,
        tokens,
        CircuitBreaker(settings.circuit_failure_threshold, settings.circuit_reset_seconds),
        call_client,
    )
    member_client = overrides.member_client or HttpMemberClient(
        settings.member_service_url,
        tokens,
        CircuitBreaker(settings.circuit_failure_threshold, settings.circuit_reset_seconds),
        call_client,
    )
    push = overrides.push or _push_gateway(settings, httpx.Client(timeout=settings.push_http_timeout_seconds))

    outings, alerts, schedules = MariaDbOutingRepository(uow), MariaDbAlertRepository(uow), MariaDbScheduleTable(uow)
    outbox, processed = MariaDbOutboxRepository(uow), MariaDbProcessedEventRepository(uow)
    audit, admin_log = MariaDbLocationAuditLog(uow), MariaDbAdminActionLog(uow)
    records, cheers, points = MariaDbRecordRepository(uow), MariaDbCheerRepository(uow), MariaDbPointLedger(uow)
    location_store = EncryptedLocationStore(
        location_db,
        AesGcmLocationCipher(settings.location_encryption_key_id, settings.location_encryption_key.get_secret_value()),
    )

    retention = LocationRetentionService(outings, location_store, config)
    closer = OutingCloser(outings, schedules, outbox)
    correction = SeparationCorrectionService(uow, outings, location_store, outbox, audit, clock)
    withdrawal = LocationWithdrawalService(uow, outings, location_store, audit, schedules, config, clock)
    accrual = PointAccrualService(points, config, clock)
    inactivity = InactivityCheckService(uow, outings, schedules, outbox, audit, closer, config, clock)
    surveys = SurveyService(uow, records, outings, schedules, outbox, clock)
    nightly = LocationNightlyService(uow, location_store, audit, retention, config, clock)

    key_status = overrides.key_status or (member_client if isinstance(member_client, HttpMemberClient) else None)
    api = ServiceContainer(
        auth=AuthService(
            JwtTokenVerifier(
                settings.token_public_key.get_secret_value(), settings.token_issuer, settings.service_name,
            ),
            key_status,
        ),
        health=HealthService(
            MariaDbHealthProbe(db),
            location_queue,
            subscription_queue,
            clock,
            settings.service_name,
            settings.service_version,
        ),
        walk_start=WalkStartService(
            uow, outings, outbox, audit, config, course_client, member_client, location_store, clock
        ),
        notifications=NotificationFeedService(outings, outbox, config),
        location_ingest=LocationIngestService(location_queue),
        location_pause=LocationPauseService(uow, outings, audit),
        location_notice=LocationNoticeService(uow, outings, audit, clock),
        memory_map=MemoryMapConsentService(uow, outings, location_store, config, clock),
        rest_alert=RestAlertService(uow, outings, alerts, schedules, outbox, clock),
        rest_signal=RestSignalService(uow, outings, outbox, clock),
        rest=RestService(uow, outings, outbox, clock),
        inactivity=inactivity,
        finish=WalkFinishService(uow, outings, audit, closer, retention, clock),
        record_query=RecordQueryService(outings, records, config),
        review=ReviewService(uow, records, outbox, clock),
        photo=PhotoService(uow, records, storage, outbox, config, clock),
        survey=surveys,
        like=CourseLikeService(uow, records, outbox, clock),
        memory_query=MemoryQueryService(records, outings, cheers, points, storage, location_store, config, clock),
        cheer_query=CheerQueryService(outings, cheers, points, config),
        cheer_send=CheerSendService(uow, cheers, config),
        admin_location=AdminLocationService(uow, outings, location_store, admin_log, audit, withdrawal, config, clock),
    )

    record_save = RecordSaveService(uow, processed, outings, records, cheers, schedules, outbox, config, clock)
    cheer_open = CheerOpenService(uow, processed, outings, cheers, accrual, outbox, clock)
    handlers = {
        REST_STARTED: cheer_open.handle,
        WALK_ENDED: record_save.handle,
        WALK_STOPPED: record_save.handle,
        REVIEW_POSTED: lambda event: accrual.handle_posted(event, processed, uow),
        PHOTO_POSTED: lambda event: accrual.handle_posted(event, processed, uow),
    }
    workers = WorkerContainer(
        location_consumer=LocationQueueConsumer(
            location_queue, LocationSaveService(uow, outings, location_store, config, correction, clock), config
        ),
        subscription_consumer=SubscriptionConsumer(
            subscription_queue, ConsentWithdrawnHandler(uow, processed, outings, withdrawal, clock), config
        ),
        event_relay=EventRelayService(uow, outbox, publisher, config, clock),
        push_dispatch=PushDispatchService(uow, outbox, outings, push, clock),
        inner_dispatcher=InnerEventDispatcher(uow, outbox, clock, handlers),
        schedule=ScheduleWorkerService(
            UnconfirmedAlertService(uow, outings, alerts, schedules, outbox, clock),
            inactivity,
            surveys,
            RetentionDeleteJobService(uow, schedules, withdrawal, clock),
            nightly,
            RetentionCleanupService(MariaDbRetentionRepository(uow), config, clock),
            clock,
        ),
        config=config,
    )
    return Assembly(api, workers, (db, location_db))
