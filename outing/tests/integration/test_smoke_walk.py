"""걷기 흐름 통합 시험(시작 → 준비 → 위치 → 알림)."""

import pytest

from tests.integration.conftest import World

pytestmark = pytest.mark.integration


def start_body(couple, course_id="3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f10", request_id=None):
    import uuid

    return {
        "course_id": course_id,
        "bundle_version": 3,
        "start_request_id": request_id or str(uuid.uuid4()),
        "pacesetter_person_id": couple.weak,
    }


def test_start_returns_created(world: World):
    couple = world.new_couple()
    res = world.client.post("/outings", json=start_body(couple), headers=world.parent(couple.weak, couple))
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["result"] == "CREATED"
