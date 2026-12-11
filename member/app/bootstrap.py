"""회원 서비스 조립 지점. 설정 로딩 → 구현체 생성 → 서비스 조립을 이곳에서만 수행함."""
import boto3
from sqlalchemy.orm import sessionmaker

from app.application.models import ApiConfig
from app.application.ports import SmsGatewayPort, TokenVerifierPort
from app.application.services import MemberServices
from app.application.services.auth_service import AuthService
from app.application.services.child_link_service import ChildLinkService
from app.application.services.consent_service import ConsentService
from app.application.services.context import MemberContext
from app.application.services.couple_query_service import CoupleQueryService
from app.application.services.couple_service import CoupleService
from app.application.services.device_service import DeviceService
from app.application.services.event_relay_service import EventRelayService
from app.application.services.finish_notice_service import FinishNoticeService
from app.application.services.my_info_service import MyInfoService
from app.application.services.pending_cleanup_service import PendingCleanupService
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.application.services.rights_request_service import RightsRequestService
from app.application.services.sharing_service import SharingService
from app.application.services.signup_service import SignupService
from app.application.services.sms_service import SmsService
from app.infrastructure.broker_event_publisher import BrokerEventPublisher
from app.infrastructure.broker_queue_subscriber import BrokerQueueSubscriber
from app.infrastructure.clock_random import SecureRandom, SystemClock
from app.infrastructure.config_store_reader import ConfigStoreReader
from app.infrastructure.database import DbSessionContext, create_engine_for
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.gateway_revocation_adapter import GatewayRevocationAdapter
from app.infrastructure.health_probe import BackingServiceHealthProbe
from app.infrastructure.jwt_token_issuer import JwtTokenIssuer
from app.infrastructure.jwt_token_verifier import GatewayClaimsVerifier, JwtTokenVerifier
from app.infrastructure.log_measurement import LogMeasurement
from app.infrastructure.mariadb_audit_log_repository import MariaDbAuditLogRepository
from app.infrastructure.mariadb_child_repository import MariaDbChildRepository
from app.infrastructure.mariadb_consent_repository import MariaDbConsentRepository
from app.infrastructure.mariadb_couple_repository import MariaDbCoupleRepository
from app.infrastructure.mariadb_device_repository import MariaDbDeviceRepository
from app.infrastructure.mariadb_outbox_repository import MariaDbOutboxRepository
from app.infrastructure.mariadb_processed_event_repository import MariaDbProcessedEventRepository
from app.infrastructure.mariadb_retention_repository import MariaDbRetentionRepository
from app.infrastructure.mariadb_rights_request_repository import MariaDbRightsRequestRepository
from app.infrastructure.mariadb_sms_log_repository import MariaDbSmsLogRepository
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork
from app.infrastructure.mariadb_verification_repository import MariaDbVerificationRepository
from app.infrastructure.operator_directory import SeedFileOperatorDirectory
from app.infrastructure.secret_hasher import ScryptSecretHasher
from app.infrastructure.settings import Settings, load_api_settings, load_server_settings, load_settings
from app.infrastructure.sms_provider_gateway import FakeSmsGateway, SmsProviderGateway


def load_api_config() -> ApiConfig:
    """API 진입점 설정(CORS·로그 레벨)을 읽어 application DTO로 변환함."""
    settings = load_api_settings()
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    return ApiConfig(cors_allowed_origins=origins, log_level=settings.log_level,
                     operator_local_login_enabled=settings.operator_local_login_enabled)


def load_server_address() -> tuple[str, int]:
    """API 서버 대기 주소(호스트, 포트)를 환경변수에서 읽어 반환함."""
    server = load_server_settings()
    return server.app_host, server.app_port


def create_verifier() -> TokenVerifierPort:
    """AUTH_MODE에 맞는 토큰 검증기를 만듦(local_jwt는 직접 검증, gateway_claims는 Gateway 클레임 머리 읽기)."""
    settings = load_settings()
    if settings.auth_mode == "gateway_claims":
        return GatewayClaimsVerifier()
    return JwtTokenVerifier(settings.token_public_key, settings.token_issuer, settings.service_token_public_key,
                            settings.service_token_audience, _split(settings.internal_allowed_callers))


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _boto_client(settings: Settings, service: str):  # noqa: ANN202
    """AWS 클라이언트를 만듦. 로컬 대체(moto)는 AWS_ENDPOINT_URL로 가리키고 키는 표준 환경변수에서 읽음."""
    return boto3.client(service, region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)


def _create_sms_gateway(settings: Settings) -> SmsGatewayPort:
    """SMS_MODE에 따라 SENS 실발송 또는 가짜(파일 기록) 어댑터를 고름."""
    if settings.sms_mode == "fake":
        return FakeSmsGateway(settings.sms_local_outbox_file)
    missing = [name for name, value in (("NCP_ACCESS_KEY", settings.ncp_access_key),
                                        ("NCP_SECRET_KEY", settings.ncp_secret_key),
                                        ("NCP_SENS_SERVICE_ID", settings.ncp_sens_service_id),
                                        ("SMS_SENDER_NUMBER", settings.sms_sender_number)) if not value]
    if missing:
        raise RuntimeError("SMS_MODE=sens에 필요한 환경변수가 없음: " + ", ".join(missing))
    return SmsProviderGateway(
        settings.sens_base_url, settings.ncp_sens_service_id, settings.ncp_access_key,  # type: ignore[arg-type]
        settings.ncp_secret_key.get_secret_value(), settings.sms_sender_number,  # type: ignore[union-attr, arg-type]
        settings.sms_lms_subject, settings.sms_timeout_seconds, settings.sms_retry_attempts,
        settings.sms_breaker_failure_threshold, settings.sms_breaker_open_seconds)


def create_service() -> MemberServices:
    """설정을 읽어 포트 구현체를 만들고 서비스 묶음을 조립함. 구현체 생성은 이곳에서만 함."""
    settings = load_settings()
    engine = create_engine_for(settings)
    db = DbSessionContext(sessionmaker(engine, expire_on_commit=False))
    search_key = settings.search_hash_key.get_secret_value().encode()
    cipher = FieldCipher(settings.field_encryption_key.get_secret_value(), settings.field_encryption_key_version,
                         search_key)
    clock = SystemClock()
    issuer = JwtTokenIssuer(settings.token_private_key.get_secret_value(), settings.token_public_key,
                            settings.token_key_id, settings.token_issuer, clock.now)
    ctx = MemberContext(
        clock=clock, random=SecureRandom(), uow=MariaDbUnitOfWork(db),
        config=ConfigStoreReader(db, settings.config_cache_ttl_seconds),
        hasher=ScryptSecretHasher(search_key, settings.secret_hash_cost),
        couples=MariaDbCoupleRepository(db, cipher), children=MariaDbChildRepository(db, cipher),
        codes=MariaDbVerificationRepository(db, cipher), devices=MariaDbDeviceRepository(db),
        revocations=GatewayRevocationAdapter(db), tokens=issuer, consents=MariaDbConsentRepository(db, cipher),
        audits=MariaDbAuditLogRepository(db), rights=MariaDbRightsRequestRepository(db),
        sms_logs=MariaDbSmsLogRepository(db, cipher), outbox=MariaDbOutboxRepository(db, cipher),
        processed=MariaDbProcessedEventRepository(db))
    sqs, sns = _boto_client(settings, "sqs"), _boto_client(settings, "sns")
    couple_query = CoupleQueryService(ctx)
    return MemberServices(
        signup=SignupService(ctx),
        auth=AuthService(ctx, SeedFileOperatorDirectory(settings.operator_seed_file),
                         settings.operator_local_login_enabled),
        consent=ConsentService(ctx, couple_query), couple=CoupleService(ctx, couple_query),
        couple_query=couple_query, device=DeviceService(ctx), child_link=ChildLinkService(ctx),
        sharing=SharingService(ctx), my_info=MyInfoService(ctx),
        rights=RightsRequestService(ctx, couple_query), sms=SmsService(ctx, _create_sms_gateway(settings)),
        event_relay=EventRelayService(ctx, BrokerEventPublisher(sns, settings.event_topic_arn), LogMeasurement()),
        finish_notice=FinishNoticeService(ctx), pending_cleanup=PendingCleanupService(ctx),
        retention=RetentionCleanupService(ctx, MariaDbRetentionRepository(db)),
        health=BackingServiceHealthProbe(db, sqs, settings.subscription_queue_url),
        queue=BrokerQueueSubscriber(sqs, settings.subscription_queue_url))
