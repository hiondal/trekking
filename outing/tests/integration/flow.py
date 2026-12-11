"""통합 시험 공통 흐름 도우미."""

import uuid
from typing import Any

from tests.integration.conftest import Couple, World

COURSE_ID = "3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f10"


def start_body(couple: Couple, request_id: str | None = None, **over: Any) -> dict[str, Any]:
    """함께 걷기 시작 요청 본문."""
    body: dict[str, Any] = {
        "course_id": COURSE_ID,
        "bundle_version": 3,
        "start_request_id": request_id or str(uuid.uuid4()),
        "pacesetter_person_id": couple.weak,
    }
    body.update(over)
    return body


def ready_body(visible: bool = False) -> dict[str, Any]:
    """준비 요청 본문."""
    return {"location_consent_version": "v1", "permissions_granted": True, "location_visible_to_partner": visible}


def walking_outing(world: World, couple: Couple) -> str:
    """두 분이 준비를 마친 진행 중 나들이를 만들고 번호를 돌려줌."""
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert res.status_code == 201, res.text
    outing_id: str = res.json()["outing_id"]
    for person in (couple.weak, couple.strong):
        ready = world.client.post(
            f"/outings/{outing_id}/readiness", json=ready_body(), headers=world.parent(person, couple)
        )
        assert ready.status_code == 200, ready.text
    assert ready.json()["status"] == "IN_PROGRESS"
    return outing_id


def points(person_seq_start: int, count: int, world: World, accuracy: float = 10.0, gap_seconds: int = 30):
    """위치 점 묶음(시계 기준)."""
    from datetime import timedelta

    base = world.clock.now()
    return [
        {
            "seq": person_seq_start + i,
            "recorded_at": (base + timedelta(seconds=gap_seconds * i)).isoformat(),
            "lat": 37.5 + i * 0.0001,
            "lng": 127.0,
            "accuracy_meters": accuracy,
            "active": True,
        }
        for i in range(count)
    ]
