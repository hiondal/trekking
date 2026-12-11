"""표현 계층 헬스체크 테스트."""

from fastapi.testclient import TestClient

from app.application.models import ApiConfig
from app.bootstrap import load_api_config
from app.presentation.api import create_app


class FakeService:
    """서비스 모양의 가짜. 헬스체크가 서비스 조립 없이 동작함을 확인하는 용도."""


def test_health_returns_up_without_backing_services():
    """환경변수·백킹서비스 없이 /health가 UP을 반환함."""
    app = create_app(FakeService(), ApiConfig())
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "UP"
    assert body["service"] == "course"
    assert response.headers["X-Request-Id"]


def test_cors_origins_are_split_from_environment(monkeypatch):
    """CORS_ALLOWED_ORIGINS 쉼표 목록이 Origin 리스트로 분리됨."""
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://a.test, http://b.test ,")
    assert load_api_config().cors_allowed_origins == ["http://a.test", "http://b.test"]
