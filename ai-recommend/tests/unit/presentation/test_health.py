"""골격 시험: /health 응답(API 명세 HealthResponse)과 서비스 미주입 시 지연 조립 동작 확인."""
from datetime import datetime

from fastapi.testclient import TestClient

from app.presentation.api import create_app


def test_health_returns_up_with_contract_fields():
    client = TestClient(create_app(service=object()))
    res = client.get("/health")
    body = res.json()
    assert res.status_code == 200
    assert body["status"] == "UP"
    assert body["service"] == "ai-recommend"
    assert body["version"]
    assert datetime.fromisoformat(body["checked_at"]).tzinfo is not None
