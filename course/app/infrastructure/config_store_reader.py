"""설정 표(config_entry) 읽기 어댑터.

표 전체를 프로세스 안에 잠시 보관함(Cache-Aside, 기한 CONFIG_CACHE_TTL_SECONDS).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.application.models.common import DependencyUnavailableError
from app.application.ports import ConfigPort
from app.infrastructure.database import json_load

logger = logging.getLogger(__name__)


class ConfigStoreReader(ConfigPort):
    """ConfigPort를 config_entry 표로 구현함. 업무 트랜잭션과 별개 연결로 읽음."""

    def __init__(self, engine: Engine, ttl_seconds: int):
        self._engine, self._ttl = engine, ttl_seconds
        self._lock = threading.Lock()
        self._cached: dict[str, Any] | None = None
        self._loaded_at = 0.0

    def get_snapshot(self) -> dict[str, Any]:
        """설정 키 → 값 전체를 돌려줌.

        방법: 캐시 기한 안이면 보관한 값을, 지났으면 표를 다시 읽음. 다시 읽기에 실패하면 마지막 값을 계속 씀.
        예외: 한 번도 읽지 못했는데 표도 못 읽으면 DependencyUnavailableError.
        """
        with self._lock:
            if self._cached is not None and time.monotonic() - self._loaded_at < self._ttl:
                return self._cached
            try:
                self._cached = self._read()
                self._loaded_at = time.monotonic()
            except SQLAlchemyError as exc:
                if self._cached is None:
                    raise DependencyUnavailableError("설정 표를 읽지 못함") from exc
                logger.warning("설정 표 읽기 실패, 마지막 값 유지: %s", exc)
            return self._cached

    def get_fresh_snapshot(self) -> dict[str, Any]:
        """캐시 기한과 상관없이 표를 다시 읽고 캐시를 갱신함.

        예외: 읽기 실패면 DependencyUnavailableError(아웃박스가 다시 시도).
        """
        with self._lock:
            try:
                self._cached = self._read()
            except SQLAlchemyError as exc:
                raise DependencyUnavailableError("설정 표를 읽지 못함") from exc
            self._loaded_at = time.monotonic()
            return self._cached

    def _read(self) -> dict[str, Any]:
        with self._engine.connect() as conn:
            rows = conn.execute(text("SELECT config_key, config_value FROM config_entry")).all()
        return {key: json_load(value) for key, value in rows}
