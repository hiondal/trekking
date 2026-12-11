"""나들이 서비스 FastAPI 진입점. 요청 변환 · 서비스 호출 · 오류 응답만 담당함."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.application.container import ServiceContainer
from app.application.models import ApiConfig
from app.presentation.errors import register_error_handlers
from app.presentation.routers import external, health, record, walk


def create_app(service: ServiceContainer | None = None, config: ApiConfig | None = None) -> FastAPI:
    """FastAPI 앱 생성.

    service · config를 주입하면 그대로 쓰고(시험은 가짜 주입), 없으면 bootstrap이 조립함.
    """
    if config is None:
        from app.bootstrap import load_api_config  # 지연 import: 주입 시 환경변수를 읽지 않음

        config = load_api_config()
    if service is None:
        from app.bootstrap import create_service  # 지연 import

        service = create_service()
    logging.basicConfig(level=config.log_level)

    app = FastAPI(title="outing-service", version=config.service_version)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_allowed_origins,  # CORS_ALLOWED_ORIGINS, 하드코딩 금지
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.service = service
    app.state.auth_mode = config.auth_mode
    register_error_handlers(app)
    for router in (health.router, walk.router, record.router, external.router):
        app.include_router(router)
    return app
