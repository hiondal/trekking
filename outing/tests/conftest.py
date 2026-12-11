"""시험 공통 설정: 환경변수 읽기, 통합 시험 표시, 설정 값 기본."""

import os
import re
from pathlib import Path

import pytest

RUN_XML = Path(__file__).resolve().parent.parent / ".run" / "outing.run.xml"


def _load_run_environment() -> None:
    """실행 구성(.run/outing.run.xml)의 비밀 아닌 환경변수를 기본값으로 채움(이미 있으면 유지)."""
    if not RUN_XML.exists():
        return
    for name, value in re.findall(r'<env name="([^"]+)" value="([^"]*)"', RUN_XML.read_text(encoding="utf-8")):
        os.environ.setdefault(name, value)


_load_run_environment()


def pytest_configure(config: pytest.Config) -> None:
    """integration 표시 등록."""
    config.addinivalue_line("markers", "integration: 실제 MariaDB · moto(SNS · SQS · S3)에 붙는 시험")
