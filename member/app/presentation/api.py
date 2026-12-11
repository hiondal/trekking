"""회원 서비스 FastAPI 진입점. 요청 변환·서비스 호출·오류 응답만 담당함."""
import logging
from datetime import UTC, datetime

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.application.models.api import HealthResponse, ReadinessResponse
from app.application.models.common import ApiConfig
from app.application.ports import TokenVerifierPort
from app.application.services import MemberServices
from app.presentation.claims import ApiContext
from app.presentation.error_handlers import register_error_handlers
from app.presentation.routers.admin_rights_router import build_admin_rights_router
from app.presentation.routers.auth_router import build_auth_router
from app.presentation.routers.child_router import build_child_router
from app.presentation.routers.consent_router import build_consent_document_router, build_consent_router
from app.presentation.routers.device_router import build_device_router
from app.presentation.routers.internal_router import build_internal_router
from app.presentation.routers.my_info_router import build_my_info_router
from app.presentation.routers.signup_router import build_signup_router


def create_app(service: MemberServices | None = None, config: ApiConfig | None = None,
               verifier: TokenVerifierPort | None = None) -> FastAPI:
    """FastAPI 앱을 생성함.

    인자: service·config·verifier를 주입하면 그대로 쓰고(테스트는 가짜 주입), 없으면 bootstrap이 지연 조립함.
    반환값: 경로 34개 · CORS · 오류 처리기가 등록된 FastAPI 앱임. /health는 백킹서비스 없이도 동작함.
    """
    if config is None:
        from app.bootstrap import load_api_config  # 지연 import: 주입 시 환경변수를 읽지 않음

        config = load_api_config()
    logging.basicConfig(level=config.log_level)

    def build_service() -> MemberServices:
        from app.bootstrap import create_service

        return create_service()

    def build_verifier() -> TokenVerifierPort:
        from app.bootstrap import create_verifier

        return create_verifier()

    api = ApiContext(build_service, build_verifier, service, verifier)
    app = FastAPI(title="member-service", version=config.service_version)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_allowed_origins,  # CORS_ALLOWED_ORIGINS, 하드코딩 금지
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id", "Retry-After"],
    )
    register_error_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["Health"], operation_id="getHealth")
    def health() -> HealthResponse:
        """기동 확인용 헬스체크. 백킹서비스 연결 여부는 확인하지 않음."""
        return HealthResponse(status="UP", service=config.service_name, version=config.service_version,
                              checked_at=datetime.now(UTC))

    @app.get("/ready", response_model=ReadinessResponse, tags=["Health"], operation_id="getReadiness",
             responses={503: {"model": ReadinessResponse}})
    def ready(response: Response) -> ReadinessResponse:
        """DB와 구독 대기열 연결을 확인함. 하나라도 실패하면 503."""
        checks = api.services().health.check()
        ok = all(value == "UP" for value in checks.values())
        response.status_code = 200 if ok else 503
        return ReadinessResponse(status="READY" if ok else "NOT_READY", checks=checks, checked_at=datetime.now(UTC))

    for build in (build_signup_router, build_auth_router, build_consent_router,
                  build_consent_document_router, build_device_router,
                  build_child_router, build_my_info_router, build_admin_rights_router, build_internal_router):
        app.include_router(build(api))
    return app
