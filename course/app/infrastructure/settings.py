"""코스 서비스 환경변수 설정 로더.

실제 값은 루트 .env와 서비스 .env(뒤쪽 우선)에서 주입함. 이 파일에는 이름과 타입만 정의함.
"""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILES = ("../.env", ".env")  # 루트 .env → 서비스 .env 순서로 읽음(뒤쪽 우선)


class ApiSettings(BaseSettings):
    """API 진입점 설정. 백킹서비스 연결 정보 없이도 /health가 동작하도록 Settings와 분리함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    cors_allowed_origins: str = ""  # CORS_ALLOWED_ORIGINS, 쉼표 구분 Origin 목록
    log_level: str = "INFO"  # LOG_LEVEL
    auth_mode: Literal["local_jwt", "gateway_claims"] = "local_jwt"  # AUTH_MODE
    bundle_static_enabled: bool = False  # BUNDLE_STATIC_ENABLED, 로컬만 정적 묶음을 직접 내어 줌(운영 꺼짐)


class ServerSettings(BaseSettings):
    """API 서버 대기 주소 설정. run_api.py가 사용함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    app_host: str = "0.0.0.0"  # APP_HOST, 대기 주소
    app_port: int  # APP_PORT, 로컬 포트는 환경변수로 주입(기본값 없음)


class Settings(BaseSettings):
    """백킹서비스 · 바깥 연동 설정. 필수 값이 없으면 조립 시 ValidationError로 누락을 알림."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    app_env: Literal["local", "test", "prod"]  # APP_ENV
    auth_mode: Literal["local_jwt", "gateway_claims"]  # AUTH_MODE
    config_cache_ttl_seconds: int  # CONFIG_CACHE_TTL_SECONDS, 설정 표 프로세스 안 캐시 기한

    db_host: str  # DB_HOST
    db_port: int  # DB_PORT
    db_name: str  # DB_NAME
    db_user: str  # DB_USER, 런타임 계정
    db_password: SecretStr  # DB_PASSWORD
    db_pool_size: int = 5  # DB_POOL_SIZE
    member_service_url: str  # MEMBER_SERVICE_URL, 동기 호출 대상 주소

    aws_region: str  # AWS_REGION
    aws_endpoint_url: str | None = None  # AWS_ENDPOINT_URL, 로컬 moto 주소(운영은 비움)
    event_topic_arn: str  # EVENT_TOPIC_ARN, 사건 주제
    subscription_queue_url: str  # SUBSCRIPTION_QUEUE_URL, 코스 구독 대기열
    photo_bucket: str  # PHOTO_BUCKET
    photo_key_prefix: str = "course/"  # PHOTO_KEY_PREFIX, 코스 사진 키 접두어(나들이와 같은 버킷 공유)
    photo_url_ttl_seconds: int = 3600  # PHOTO_URL_TTL_SECONDS, 사진 보기 주소 기한(CDN 주소가 없을 때)
    bundle_bucket: str  # BUNDLE_BUCKET
    cdn_distribution_id: str | None = None  # CDN_DISTRIBUTION_ID, 비우면 CDN 무효화 생략
    bundle_static_enabled: bool = False  # BUNDLE_STATIC_ENABLED, 로컬만 /bundles/** 직접 내어 줌(G-1)

    token_public_key: str = ""  # TOKEN_PUBLIC_KEY, 사람 토큰 검증 공개 키(PEM, 줄바꿈은 \n 가능)
    service_token_public_key: str = ""  # SERVICE_TOKEN_PUBLIC_KEY, 서비스 토큰 검증 공개 키
    internal_service_token: SecretStr = SecretStr("")  # INTERNAL_SERVICE_TOKEN, 서비스 토큰 서명 개인 키(PEM)
    service_token_ttl_seconds: int = 60  # SERVICE_TOKEN_TTL_SECONDS, 보내는 서비스 토큰 기한
    jwt_algorithm: str = "ES256"  # JWT_ALGORITHM, 사람 토큰(회원 서비스 발급) 서명 방식
    service_jwt_algorithm: str = "RS256"  # SERVICE_JWT_ALGORITHM, 서비스 토큰 서명 · 검증 방식(로컬 키 쌍은 RSA)

    circuit_failure_threshold: int = 5  # CIRCUIT_FAILURE_THRESHOLD, 연속 실패 몇 번에 차단기를 여는지
    circuit_open_seconds: int = 300  # CIRCUIT_OPEN_SECONDS, 차단기가 열려 있는 시간

    data_go_kr_service_key: SecretStr = SecretStr("")  # DATA_GO_KR_SERVICE_KEY, 공공데이터포털 인증키(Decoding)
    data_go_kr_mobile_app: str = "same-walk"  # DATA_GO_KR_MOBILE_APP, 두루누비 요청 변수 MobileApp(서비스 이름)
    kma_base_url: str = "https://apis.data.go.kr/1360000"  # KMA_BASE_URL
    kma_warning_station_id: str = "109"  # KMA_WARNING_STATION_ID, 특보 발표 지점(109 = 수도권 관할)
    public_data_base_url: str = "https://apis.data.go.kr"  # PUBLIC_DATA_BASE_URL
    public_data_trail_path: str = "/1400000/trailInfoService/getforestspatialdataservice"  # PUBLIC_DATA_TRAIL_PATH
    public_data_fire_control_url: str = (
        ""  # PUBLIC_DATA_FIRE_CONTROL_URL, 산불 입산통제 요청 주소(전체 URL, 비우면 꺼짐)
    )
    durunubi_base_url: str = "https://apis.data.go.kr/B551011/Durunubi"  # DURUNUBI_BASE_URL
    durunubi_max_pages: int = 5  # DURUNUBI_MAX_PAGES, 코스 목록을 한 번에 최대 몇 쪽(쪽당 100건)까지 읽는지
    national_park_base_url: str = ""  # NATIONAL_PARK_BASE_URL
    national_park_fetch_enabled: bool = False  # NATIONAL_PARK_FETCH_ENABLED, 기본 꺼짐(수기 확인)


class MigrationSettings(BaseSettings):
    """Alembic 전용 설정. 마이그레이션 계정(DDL 권한)만 읽고 런타임 계정 · 바깥 연동 값은 요구하지 않음."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    db_host: str  # DB_HOST
    db_port: int  # DB_PORT
    db_name: str  # DB_NAME
    db_migration_user: str  # DB_MIGRATION_USER
    db_migration_password: SecretStr  # DB_MIGRATION_PASSWORD


def load_migration_settings() -> MigrationSettings:
    """마이그레이션 설정을 환경변수에서 읽음. 예외: 필수 환경변수가 없으면 ValidationError."""
    return MigrationSettings()


def load_api_settings() -> ApiSettings:
    """API 진입점 설정을 환경변수에서 읽어 반환함."""
    return ApiSettings()


def load_server_settings() -> ServerSettings:
    """서버 대기 주소 설정을 환경변수에서 읽어 반환함.

    예외: APP_PORT가 없으면 pydantic ValidationError를 발생시킴.
    """
    return ServerSettings()


def load_settings() -> Settings:
    """백킹서비스 연결 설정을 환경변수에서 읽어 반환함.

    예외: 필수 환경변수가 없으면 pydantic ValidationError를 발생시킴.
    """
    return Settings()
