"""코스 서비스 환경변수 설정 로더.

실제 값은 루트 .env와 서비스 .env(뒤쪽 우선)에서 주입함. 이 파일에는 이름과 타입만 정의함.
"""
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILES = ("../.env", ".env")  # 루트 .env → 서비스 .env 순서로 읽음(뒤쪽 우선)


class ApiSettings(BaseSettings):
    """API 진입점 설정. 백킹서비스 연결 정보 없이도 /health가 동작하도록 Settings와 분리함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    cors_allowed_origins: str = ""  # CORS_ALLOWED_ORIGINS, 쉼표 구분 Origin 목록
    log_level: str = "INFO"  # LOG_LEVEL


class ServerSettings(BaseSettings):
    """API 서버 대기 주소 설정. run_api.py가 사용함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    app_host: str = "0.0.0.0"  # APP_HOST, 대기 주소
    app_port: int  # APP_PORT, 로컬 { "8081" if False else "" }포트는 환경변수로 주입(기본값 없음)


class Settings(BaseSettings):
    """백킹서비스 연결 설정. 필수 값이 없으면 조립 시 ValidationError로 누락을 알림."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    app_env: Literal["local", "test", "prod"]  # APP_ENV
    auth_mode: Literal["local_jwt", "gateway_claims"]  # AUTH_MODE
    config_cache_ttl_seconds: int  # CONFIG_CACHE_TTL_SECONDS, 설정 표 프로세스 안 캐시 기한

    db_host: str  # DB_HOST
    db_port: int  # DB_PORT
    db_name: str  # DB_NAME
    db_user: str  # DB_USER, 런타임 계정
    db_password: SecretStr  # DB_PASSWORD
    member_service_url: str  # MEMBER_SERVICE_URL, 동기 호출 대상 주소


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
