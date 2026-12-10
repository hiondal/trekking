"""나들이 서비스 조립 지점. 설정 로딩 → 구현체 생성 → 서비스 조립을 이곳에서만 수행함."""
from dataclasses import dataclass

from app.application.models import ApiConfig
from app.infrastructure.settings import load_api_settings, load_server_settings


@dataclass(frozen=True)
class ServiceContainer:
    """나들이 서비스 유스케이스 묶음. 서비스 클래스는 구현 단계에서 필드로 추가함."""


def load_api_config() -> ApiConfig:
    """API 진입점 설정(CORS·로그 레벨)을 읽어 application DTO로 변환함."""
    settings = load_api_settings()
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    return ApiConfig(cors_allowed_origins=origins, log_level=settings.log_level)


def load_server_address() -> tuple[str, int]:
    """API 서버 대기 주소(호스트, 포트)를 환경변수에서 읽어 반환함."""
    server = load_server_settings()
    return server.app_host, server.app_port


def create_service() -> ServiceContainer:
    """포트 구현체를 생성해 서비스 묶음을 조립함. 설정 로딩·어댑터 생성은 API 구현 단계에서 추가함."""
    return ServiceContainer()
