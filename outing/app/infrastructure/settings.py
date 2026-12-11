"""나들이 서비스 환경변수 설정 로더.

실제 값은 실행 환경변수 → 서비스 .env → 루트 .env 순서로 주입함. 이 파일에는 이름 · 타입 · 비밀 아닌 기본값만 둠.
"""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILES = ("../.env", ".env")


class ApiSettings(BaseSettings):
    """API 진입점 설정. 백킹서비스 연결 정보 없이도 /health가 동작하도록 Settings와 분리함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    cors_allowed_origins: str = ""  # CORS_ALLOWED_ORIGINS, 쉼표 구분 Origin 목록
    log_level: str = "INFO"  # LOG_LEVEL
    auth_mode: str = "local_jwt"  # AUTH_MODE(local_jwt | gateway_claims)


class ServerSettings(BaseSettings):
    """API 서버 대기 주소 설정. run_api.py가 사용함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    app_host: str = "0.0.0.0"  # APP_HOST
    app_port: int  # APP_PORT(로컬 8083), 기본값 없음


class Settings(BaseSettings):
    """백킹서비스 · 인증 · 바깥 연동 설정. 필수 값이 없으면 조립 때 ValidationError."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    app_env: Literal["local", "test", "prod"]  # APP_ENV
    service_name: str = "outing"  # OTEL_SERVICE_NAME과 별개, 사람 토큰 aud 확인에 씀
    service_version: str = "0.1.0"
    auth_mode: Literal["local_jwt", "gateway_claims"]  # AUTH_MODE
    token_public_key: SecretStr = SecretStr("")  # TOKEN_PUBLIC_KEY(PEM, ES256 사람 토큰 검증)
    token_issuer: str = "member-service"  # TOKEN_ISSUER, 사람 토큰 발급자(회원 서비스 MEMBER_TOKEN_ISSUER와 같은 값)
    internal_service_token: SecretStr = SecretStr("")  # INTERNAL_SERVICE_TOKEN(PEM, 서비스 JWT 서명 개인 키)
    service_token_ttl_seconds: int = 60  # SERVICE_TOKEN_TTL_SECONDS
    service_token_subject: str = "outing-service"  # SERVICE_TOKEN_SUBJECT, 서비스 토큰 iss · sub(호출자 이름 규약)
    service_token_algorithm: str = "RS256"  # SERVICE_TOKEN_ALGORITHM
    config_cache_ttl_seconds: int  # CONFIG_CACHE_TTL_SECONDS

    db_host: str  # DB_HOST
    db_port: int  # DB_PORT
    db_name: str  # DB_NAME
    db_user: str  # DB_USER(outing_app)
    db_password: SecretStr  # DB_PASSWORD
    db_pool_size: int = 5  # DB_POOL_SIZE
    location_db_user: str  # LOCATION_DB_USER(outing_location)
    location_db_password: SecretStr  # LOCATION_DB_PASSWORD
    db_migration_user: str = ""  # DB_MIGRATION_USER(Alembic만)
    db_migration_password: SecretStr = SecretStr("")  # DB_MIGRATION_PASSWORD(Alembic만)

    member_service_url: str  # MEMBER_SERVICE_URL(S-3)
    course_service_url: str  # COURSE_SERVICE_URL(S-2)
    sync_call_timeout_seconds: float = 1.0  # SYNC_CALL_TIMEOUT_SECONDS(S-2 · S-3 제한 시간)
    circuit_failure_threshold: int = 5  # CIRCUIT_FAILURE_THRESHOLD
    circuit_reset_seconds: int = 30  # CIRCUIT_RESET_SECONDS

    aws_region: str  # AWS_REGION
    aws_endpoint_url: str | None = None  # AWS_ENDPOINT_URL(로컬만)
    event_topic_arn: str  # EVENT_TOPIC_ARN
    location_queue_url: str  # LOCATION_QUEUE_URL
    subscription_queue_url: str  # SUBSCRIPTION_QUEUE_URL
    photo_bucket: str  # PHOTO_BUCKET
    photo_key_prefix: str = "outing/"  # PHOTO_KEY_PREFIX(코스와 같은 버킷, 접두어로 구분)

    location_encryption_key_id: str  # LOCATION_ENCRYPTION_KEY_ID(키 판 머리)
    location_encryption_key: SecretStr  # LOCATION_ENCRYPTION_KEY(base64 32바이트, 로컬 대칭 키 구현)

    push_mode: Literal["fcm", "web_feed"] = "web_feed"  # PUSH_MODE(G-2)
    google_application_credentials: str = ""  # GOOGLE_APPLICATION_CREDENTIALS(FCM 서비스 계정 JSON 경로)
    fcm_base_url: str = "https://fcm.googleapis.com"  # FCM_BASE_URL
    push_http_timeout_seconds: float = 3.0  # PUSH_HTTP_TIMEOUT_SECONDS(httpTimeout 3초)


def load_api_settings() -> ApiSettings:
    """API 진입점 설정."""
    return ApiSettings()


def load_server_settings() -> ServerSettings:
    """서버 대기 주소 설정. APP_PORT가 없으면 ValidationError."""
    return ServerSettings()


def load_settings() -> Settings:
    """전체 설정. 필수 환경변수가 없으면 ValidationError."""
    return Settings()
