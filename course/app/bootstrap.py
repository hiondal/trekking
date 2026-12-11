"""코스 서비스 조립 지점. 설정 로딩 → 구현체 생성 → 서비스 조립을 이곳에서만 수행함."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.application.models import ApiConfig
from app.application.ports import MessageSourcePort, TokenVerifierPort
from app.application.services.bundle_service import BundleService
from app.application.services.control_service import ControlService
from app.application.services.course_detail_service import CourseDetailService
from app.application.services.course_registration_service import CourseRegistrationService
from app.application.services.departure_check_service import DepartureCheckService
from app.application.services.event_intake_service import EventIntakeService
from app.application.services.ops_service import OpsService
from app.application.services.outbox_relay_service import OutboxRelayService
from app.application.services.pass_interest_service import PassInterestService
from app.application.services.photo_service import PhotoService
from app.application.services.policy import CoursePolicy, load_policy
from app.application.services.recommendation_service import RecommendationService
from app.application.services.saved_course_service import SavedCourseService
from app.application.services.shelter_check_service import ShelterCheckService
from app.application.services.shelter_report_service import ShelterReportService
from app.application.services.weather_service import WeatherService
from app.infrastructure.aws_clients import create_aws_client
from app.infrastructure.config_store_reader import ConfigStoreReader
from app.infrastructure.database import MariaDbHealth, MariaDbUnitOfWork, create_db_engine
from app.infrastructure.gpxpy_parser import GpxpyParser
from app.infrastructure.http_member_client import HttpMemberClient
from app.infrastructure.jwt_token_verifier import JwtTokenVerifier
from app.infrastructure.kma_weather_client import KmaWeatherClient
from app.infrastructure.mariadb_course_repository import MariaDbCourseRepository
from app.infrastructure.mariadb_outbox import (
    MariaDbOperationLog,
    MariaDbOutbox,
    MariaDbProcessedEvent,
    MariaDbRetention,
)
from app.infrastructure.mariadb_recommendation_view_repository import MariaDbRecommendationViewRepository
from app.infrastructure.mariadb_source_fetch_repository import MariaDbSourceFetchRepository
from app.infrastructure.mariadb_user_data_repositories import (
    MariaDbInterestRepository,
    MariaDbSavedCourseRepository,
    MariaDbShelterReportRepository,
)
from app.infrastructure.mariadb_weather_cache import MariaDbWeatherCache
from app.infrastructure.public_control_feeds import ForestFireControlFeed, NationalParkControlFeed
from app.infrastructure.public_data_client import PublicDataClient
from app.infrastructure.public_trail_catalogs import DurunubiTrailCatalog, ForestTrailCatalog
from app.infrastructure.resilience import CircuitBreaker
from app.infrastructure.s3_bundle_storage import S3BundleStorage
from app.infrastructure.s3_photo_keys import S3PhotoKeys
from app.infrastructure.settings import Settings, load_api_settings, load_server_settings, load_settings
from app.infrastructure.sns_event_publisher import SnsEventPublisher
from app.infrastructure.sqs_message_source import SqsMessageSource
from app.infrastructure.system_clock import SystemClock


@dataclass(frozen=True)
class CourseServices:
    """코스 서비스 유스케이스 묶음. 화면 경로와 작업자가 같은 묶음을 씀."""

    recommendations: RecommendationService
    details: CourseDetailService
    saved: SavedCourseService
    interests: PassInterestService
    reports: ShelterReportService
    photos: PhotoService
    registration: CourseRegistrationService
    control: ControlService
    shelter_check: ShelterCheckService
    departure: DepartureCheckService
    bundles: BundleService
    weather: WeatherService
    ops: OpsService
    intake: EventIntakeService
    relay: OutboxRelayService
    queue: MessageSourcePort
    tokens: TokenVerifierPort
    config: ConfigStoreReader

    def policy(self) -> CoursePolicy:
        """지금 설정 표 스냅숏으로 만든 업무 정책(작업자 주기 · 시험용)."""
        return load_policy(self.config)


def load_api_config() -> ApiConfig:
    """API 진입점 설정(CORS · 로그 레벨 · 인증 방식 · 정적 묶음)을 읽어 application DTO로 변환함."""
    settings = load_api_settings()
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    return ApiConfig(
        cors_allowed_origins=origins,
        log_level=settings.log_level,
        auth_mode=settings.auth_mode,
        bundle_static_enabled=settings.bundle_static_enabled,
    )


def load_server_address() -> tuple[str, int]:
    """API 서버 대기 주소(호스트, 포트)를 환경변수에서 읽어 반환함."""
    server = load_server_settings()
    return server.app_host, server.app_port


def _breaker(settings: Settings, name: str) -> CircuitBreaker:
    return CircuitBreaker(name, settings.circuit_failure_threshold, settings.circuit_open_seconds)


def create_service() -> CourseServices:
    """설정을 읽어 포트 구현체를 만들고 서비스 묶음을 조립함.

    예외: 필수 환경변수가 없으면 ValidationError(누락 환경변수 이름이 메시지에 포함됨).
    부수효과: DB 엔진 · AWS 클라이언트를 만듦(연결은 첫 사용 때 맺음).
    """
    s = load_settings()
    engine = create_db_engine(
        s.db_host, s.db_port, s.db_name, s.db_user, s.db_password.get_secret_value(), s.db_pool_size
    )
    uow = MariaDbUnitOfWork(engine)
    clock = SystemClock()
    config = ConfigStoreReader(engine, s.config_cache_ttl_seconds)

    courses = MariaDbCourseRepository(uow)
    fetches = MariaDbSourceFetchRepository(uow)
    weather_cache = MariaDbWeatherCache(uow)
    views = MariaDbRecommendationViewRepository(uow)
    saved = MariaDbSavedCourseRepository(uow)
    interests = MariaDbInterestRepository(uow)
    report_repo = MariaDbShelterReportRepository(uow)
    outbox = MariaDbOutbox(uow)
    processed = MariaDbProcessedEvent(uow)
    oplog = MariaDbOperationLog(uow)
    retention = MariaDbRetention(uow)

    s3 = create_aws_client("s3", s.aws_region, s.aws_endpoint_url)
    sns = create_aws_client("sns", s.aws_region, s.aws_endpoint_url)
    sqs = create_aws_client("sqs", s.aws_region, s.aws_endpoint_url)
    cloudfront = create_aws_client("cloudfront", s.aws_region, s.aws_endpoint_url) if s.cdn_distribution_id else None
    photos = S3PhotoKeys(s3, s.photo_bucket, s.photo_key_prefix, s.photo_url_ttl_seconds, clock)
    storage = S3BundleStorage(s3, s.bundle_bucket, cloudfront, s.cdn_distribution_id, clock)
    publisher = SnsEventPublisher(sns, s.event_topic_arn)
    queue = SqsMessageSource(sqs, s.subscription_queue_url)

    key = s.data_go_kr_service_key.get_secret_value()
    http = httpx.Client()
    kma_client = PublicDataClient(key, _breaker(s, "기상청"), http)
    forest_client = PublicDataClient(key, _breaker(s, "산림청"), http)
    duru_client = PublicDataClient(key, _breaker(s, "두루누비"), http)
    fire_client = PublicDataClient(key, _breaker(s, "산불입산통제"), http)
    weather_api = KmaWeatherClient(kma_client, s.kma_base_url, s.kma_warning_station_id, clock)
    feeds = [
        ForestFireControlFeed(fire_client, s.public_data_fire_control_url, clock),
        NationalParkControlFeed(
            s.national_park_base_url, s.national_park_fetch_enabled, _breaker(s, "국립공원"), clock, http
        ),
    ]
    catalogs = [
        ForestTrailCatalog(forest_client, s.public_data_base_url, s.public_data_trail_path),
        DurunubiTrailCatalog(duru_client, s.durunubi_base_url, s.data_go_kr_mobile_app, s.durunubi_max_pages),
    ]
    member = HttpMemberClient(
        s.member_service_url,
        s.internal_service_token.get_secret_value(),
        s.service_jwt_algorithm,
        s.service_token_ttl_seconds,
        _breaker(s, "회원"),
        http,
    )

    weather = WeatherService(weather_cache, weather_api, outbox, uow, clock, config)
    bundles = BundleService(courses, weather_cache, storage, photos, outbox, uow, clock, config)
    return CourseServices(
        recommendations=RecommendationService(
            member, courses, weather, weather_cache, views, photos, outbox, uow, clock, config
        ),
        details=CourseDetailService(member, courses, weather_cache, views, photos, outbox, uow, clock, config),
        saved=SavedCourseService(saved, courses, member, weather_cache, views, photos, uow, clock, config),
        interests=PassInterestService(interests, uow, clock, config),
        reports=ShelterReportService(courses, report_repo, processed, uow, clock),
        photos=PhotoService(photos, config),
        registration=CourseRegistrationService(
            courses, fetches, GpxpyParser(), photos, oplog, outbox, weather_cache, uow, clock, config
        ),
        control=ControlService(courses, fetches, feeds, catalogs, oplog, outbox, uow, clock, config),
        shelter_check=ShelterCheckService(courses, report_repo, photos, oplog, outbox, uow, clock, config),
        departure=DepartureCheckService(courses, weather_cache, uow, clock, config),
        bundles=bundles,
        weather=weather,
        ops=OpsService(MariaDbHealth(engine), queue, retention, uow, clock, config, "course", "0.1.0"),
        intake=EventIntakeService(processed, views, saved, interests, courses, uow, config),
        relay=OutboxRelayService(outbox, publisher, bundles, uow, clock, config),
        queue=queue,
        tokens=JwtTokenVerifier(
            s.token_public_key, s.service_token_public_key, s.jwt_algorithm, s.service_jwt_algorithm
        ),
        config=config,
    )
