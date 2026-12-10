"""AI 추천 서비스 FastAPI 진입점. 요청 변환·서비스 호출·오류 응답만 담당함."""
import os

from fastapi import FastAPI


def create_app(service=None) -> FastAPI:
    """FastAPI 앱을 생성함.

    인자: service는 테스트에서 가짜 서비스를 주입할 때 사용함. None이면 첫 요청 시 bootstrap으로 조립함.
    반환값: /health와 업무 엔드포인트가 등록된 FastAPI 앱임.
    """
    # 설정 로더를 import하지 않으려고(계층 규칙) 문서 공개 여부만 APP_ENV에서 직접 판단함
    app_env = os.getenv("APP_ENV", "local")
    app = FastAPI(
        title="ai-recommend-service",
        version="0.1.0",
        docs_url="/docs" if app_env not in ("prod", "production") else None,
    )
    cached_service = service

    def get_service():
        """주입된 서비스를 우선 반환하고, 없으면 bootstrap으로 한 번만 조립함."""
        nonlocal cached_service
        if cached_service is None:
            from app.bootstrap import create_service  # 지연 import: 가짜 주입 테스트에서 실제 구현체 생성 방지

            cached_service = create_service()
        return cached_service

    @app.get("/health", tags=["health"])
    def health_check() -> dict:
        """서비스 기동 여부를 반환함."""
        return {"status": "ok"}

    # 업무 엔드포인트(/internal/*)는 개발 단계에서 get_service()로 서비스를 받아 이 함수 안에 등록함
    return app
