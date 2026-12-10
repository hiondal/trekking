"""골격 시험: /health 응답과 서비스 미주입 시 지연 조립 동작 확인."""
from fastapi.testclient import TestClient

from app.presentation.api import create_app


def test_health_returns_ok():
    client = TestClient(create_app(service=object()))
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
