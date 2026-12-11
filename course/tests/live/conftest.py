"""실서비스 시험 준비: BE_AI_LIVE=1일 때만 실행하고, 서비스가 떠 있는지 먼저 확인함."""

import os

import httpx
import pytest

from tests.live.harness import PORTS, load_run_env


def pytest_collection_modifyitems(config, items):
    if os.getenv("BE_AI_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="BE_AI_LIVE=1일 때만 실행(4개 서비스 · 작업자 9개 · MariaDB · moto 필요)")
    for item in items:
        if "tests/live" in str(item.fspath).replace("\\", "/"):
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def live_environment():
    """run.xml 환경변수를 시험 동안만 채우고, 서비스 4개의 /health를 확인함."""
    if os.getenv("BE_AI_LIVE") != "1":
        yield
        return
    before = dict(os.environ)
    load_run_env("course")
    for name, port in PORTS.items():
        try:
            assert httpx.get(f"http://127.0.0.1:{port}/health", timeout=3).status_code == 200
        except Exception as exc:  # 서비스 꺼짐
            pytest.fail(f"{name} 서비스({port})가 떠 있지 않음: {type(exc).__name__}")
    yield
    os.environ.clear()
    os.environ.update(before)
