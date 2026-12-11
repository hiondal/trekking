"""요청 처리 공통 의존성: 서비스 묶음 지연 조립."""

from __future__ import annotations

import threading
from typing import Any

from fastapi import Request

_lock = threading.Lock()


def get_services(request: Request) -> Any:
    """주입된 서비스 묶음을 우선 반환하고, 없으면 최초 호출 때 bootstrap으로 한 번만 조립함.

    예외: 필수 환경변수가 없으면 조립 중 pydantic ValidationError가 발생함(500으로 처리됨).
    """
    state = request.app.state
    if state.injected_services is None:
        with _lock:
            if state.injected_services is None:
                from app.bootstrap import create_service  # 지연 import: 주입 시 환경변수를 읽지 않음

                state.injected_services = create_service()
    return state.injected_services
