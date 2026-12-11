"""회원 서비스 환경변수 설정 로더.

실제 값은 루트 .env와 서비스 .env(뒤쪽 우선)에서 주입함. 이 파일에는 이름과 타입만 정의함.
업무 상수(잠김 횟수 · 기한 · 문구)는 여기 두지 않고 설정 표(member_config)에서 읽음.
"""
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILES = ("../.env", ".env")  # 루트 .env → 서비스 .env 순서로 읽음(뒤쪽 우선)


class ApiSettings(BaseSettings):
    """API 진입점 설정. 백킹서비스 연결 정보 없이도 /health가 동작하도록 Settings와 분리함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    cors_allowed_origins: str = ""  # CORS_ALLOWED_ORIGINS, 쉼표 구분 Origin 목록
    log_level: str = "INFO"  # LOG_LEVEL
    operator_local_login_enabled: bool = False  # OPERATOR_LOCAL_LOGIN_ENABLED, 운영은 꺼짐


class ServerSettings(BaseSettings):
    """API 서버 대기 주소 설정. run_api.py가 사용함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    app_host: str = "0.0.0.0"  # APP_HOST, 대기 주소
    app_port: int  # APP_PORT, 로컬 포트는 환경변수로 주입(기본값 없음)


class Settings(BaseSettings):
    """백킹서비스 연결 · 비밀 값 설정. 필수 값이 없으면 조립 시 ValidationError로 누락을 알림."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", hide_input_in_errors=True)

    app_env: Literal["local", "test", "prod"]  # APP_ENV
    auth_mode: Literal["local_jwt", "gateway_claims"]  # AUTH_MODE
    config_cache_ttl_seconds: int  # CONFIG_CACHE_TTL_SECONDS, 설정 표 프로세스 안 캐시 기한

    db_host: str  # DB_HOST
    db_port: int  # DB_PORT
    db_name: str  # DB_NAME
    db_user: str  # DB_USER, 런타임 계정
    db_password: SecretStr  # DB_PASSWORD
    db_migration_user: str | None = None  # DB_MIGRATION_USER, Alembic 전용 계정
    db_migration_password: SecretStr | None = None  # DB_MIGRATION_PASSWORD

    aws_region: str  # AWS_REGION
    aws_endpoint_url: str | None = None  # AWS_ENDPOINT_URL, 로컬 moto 주소(운영은 비움)
    event_topic_arn: str  # EVENT_TOPIC_ARN, 사건 발행 주제
    subscription_queue_url: str  # SUBSCRIPTION_QUEUE_URL, 회원 구독 대기열

    token_private_key: SecretStr = Field(validation_alias="MEMBER_TOKEN_PRIVATE_KEY")  # MEMBER_TOKEN_PRIVATE_KEY, ES256 서명 개인 키(PEM, 줄바꿈은 \n)
    token_public_key: str = Field(validation_alias="MEMBER_TOKEN_PUBLIC_KEY")  # MEMBER_TOKEN_PUBLIC_KEY, 같은 쌍의 공개 키
    token_key_id: str = Field(validation_alias="MEMBER_TOKEN_KEY_ID")  # MEMBER_TOKEN_KEY_ID, 토큰 머리 kid
    token_issuer: str = Field(validation_alias="MEMBER_TOKEN_ISSUER")  # MEMBER_TOKEN_ISSUER, 토큰 iss
    service_token_public_key: str  # SERVICE_TOKEN_PUBLIC_KEY, 서비스 JWT 검증 공개 키(PEM)
    service_token_audience: str  # SERVICE_TOKEN_AUDIENCE, 서비스 JWT aud
    internal_allowed_callers: str  # INTERNAL_ALLOWED_CALLERS, 쉼표 구분 호출 서비스 이름
    field_encryption_key: SecretStr  # FIELD_ENCRYPTION_KEY, 칸 암호 키(base64 32바이트)
    field_encryption_key_version: int  # FIELD_ENCRYPTION_KEY_VERSION, 키 판 번호
    search_hash_key: SecretStr  # SEARCH_HASH_KEY, 검색 해시 · 빠른 키 해시 HMAC 키
    secret_hash_cost: int  # SECRET_HASH_COST, 핀 · 번호 느린 해시 비용(scrypt N의 2 거듭제곱 지수)

    sms_mode: Literal["fake", "sens"]  # SMS_MODE, fake = 가짜 발송 어댑터 / sens = 네이버클라우드 SENS
    sms_local_outbox_file: str  # SMS_LOCAL_OUTBOX_FILE, 가짜 어댑터가 보낸 문자를 줄 단위로 적는 파일
    sms_timeout_seconds: float  # SMS_TIMEOUT_SECONDS, 문자 발송 한 번 제한 시간
    sms_retry_attempts: int  # SMS_RETRY_ATTEMPTS, 발송 재시도 포함 총 시도 수
    sms_breaker_failure_threshold: int  # SMS_BREAKER_FAILURE_THRESHOLD, 연속 실패로 차단기를 여는 횟수
    sms_breaker_open_seconds: int  # SMS_BREAKER_OPEN_SECONDS, 차단기가 열려 있는 시간
    sens_base_url: str = "https://sens.apigw.ntruss.com"  # SENS_BASE_URL
    ncp_access_key: str | None = None  # NCP_ACCESS_KEY
    ncp_secret_key: SecretStr | None = None  # NCP_SECRET_KEY
    ncp_sens_service_id: str | None = None  # NCP_SENS_SERVICE_ID
    sms_sender_number: str | None = None  # SMS_SENDER_NUMBER, 미리 등록한 발신번호
    sms_lms_subject: str = "쉬엄쉬엄"  # SMS_LMS_SUBJECT, 장문 문자 제목

    operator_local_login_enabled: bool = False  # OPERATOR_LOCAL_LOGIN_ENABLED
    operator_seed_file: str  # OPERATOR_SEED_FILE, 로컬 운영자 시드 계정 파일

    relay_interval_seconds: float  # RELAY_INTERVAL_SECONDS, 아웃박스 중계 주기
    consumer_wait_seconds: int  # CONSUMER_WAIT_SECONDS, 구독 대기열 긴 대기 초
    consumer_max_messages: int  # CONSUMER_MAX_MESSAGES, 한 번에 받는 최대 건수
    cleanup_run_hour_local: int  # CLEANUP_RUN_HOUR_LOCAL, 미동의 정리 하루 1회 실행 시(서비스 지역 시각)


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
