"""나들이 서비스 FastAPI 진입점. 요청 변환·서비스 호출·오류 응답만 담당함."""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.application.models import ApiConfig


def create_app(service: object | None = None, config: ApiConfig | None = None) -> FastAPI:
    """FastAPI 앱을 생성함.

    인자: service·config를 주입하면 그대로 사용하고, 없으면 bootstrap으로 조립함(테스트는 가짜 주입).
    반환값: 경로·CORS 미들웨어가 등록된 FastAPI 앱임.
    """
    if config is None:
        from app.bootstrap import load_api_config  # 지연 import: 주입 시 환경변수를 읽지 않음

        config = load_api_config()
    logging.basicConfig(level=config.log_level)

    app = FastAPI(title="outing-service", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_allowed_origins,  # CORS_ALLOWED_ORIGINS, 하드코딩 금지
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.service = service  # 업무 경로는 구현 단계에서 get_service()로 지연 조립 후 사용

    @app.get("/health")
    def health() -> dict[str, str]:
        """기동 확인용 헬스체크. 백킹서비스 연결 여부는 확인하지 않음."""
        return {"status": "UP"}

    return app
