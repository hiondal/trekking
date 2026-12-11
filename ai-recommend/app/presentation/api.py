"""AI 추천 서비스 FastAPI 진입점. 요청 변환 · 서비스 호출 · 오류 응답만 담당함."""
import os
import threading
from typing import Any

from fastapi import FastAPI

from app.presentation import error_handlers
from app.presentation.routers.health_router import build_health_router
from app.presentation.routers.internal_router import build_internal_router


def create_app(service: Any = None) -> FastAPI:
    """FastAPI 앱을 생성함.

    인자: service는 시험에서 가짜 서비스 묶음(intake · ops · token_verifier)을 주입할 때 씀.
    None이면 첫 업무 요청 때 bootstrap으로 한 번만 조립함(/health는 조립 없이 동작).
    """
    # 설정 로더를 import하지 않으려고(계층 규칙) 문서 공개 여부만 APP_ENV에서 직접 판단함
    app_env = os.getenv("APP_ENV", "local")
    app = FastAPI(title="ai-recommend-service", version="1.0.0",
                  docs_url="/docs" if app_env not in ("prod", "production") else None)
    cached = service
    lock = threading.Lock()

    def get_services() -> Any:
        """주입된 묶음을 우선 반환하고, 없으면 bootstrap으로 한 번만 조립함."""
        nonlocal cached
        if cached is None:
            with lock:
                if cached is None:
                    from app.bootstrap import create_service  # 지연 import: 가짜 주입 시험에서 실제 구현체 생성 방지

                    cached = create_service()
        return cached

    error_handlers.install(app)
    app.include_router(build_health_router(get_services))
    app.include_router(build_internal_router(get_services))
    return app
