"""묶음 발행 도구 시험: 코스마다 BundleService.publish_course를 부르고 새 판 번호를 모아 돌려줌."""
from types import SimpleNamespace

import pytest

from app.presentation.workers import publish_bundles


def test_publishes_each_course_and_reports_versions():
    calls: list[str] = []

    def publish(course_id: str) -> int | None:
        calls.append(course_id)
        return None if course_id == "missing" else len(calls)

    services = SimpleNamespace(bundles=SimpleNamespace(publish_course=publish))
    assert publish_bundles(services, ["a", "missing", "b"]) == {"a": 1, "missing": None, "b": 3}
    assert calls == ["a", "missing", "b"]


def test_failure_is_not_swallowed():
    def publish(course_id: str) -> int:
        raise RuntimeError("저장소 실패")

    with pytest.raises(RuntimeError):
        publish_bundles(SimpleNamespace(bundles=SimpleNamespace(publish_course=publish)), ["a"])
