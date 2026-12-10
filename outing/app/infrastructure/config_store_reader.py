"""설정 표(config_entry) 읽기 + 프로세스 안 캐시."""

import threading
import time
from typing import Any

from sqlalchemy import text

from app.application.models.common import ConfigSnapshot, DependencyUnavailableError
from app.application.ports import ConfigPort
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, json_load


class ConfigStoreReader(ConfigPort):
    """설정 표 전체를 캐시 기한 동안 재사용. 못 읽으면 마지막 값, 처음부터 못 읽으면 일시 불가."""

    def __init__(self, uow: MariaDbUnitOfWork, ttl_seconds: int) -> None:
        self._uow = uow
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._cached: ConfigSnapshot | None = None
        self._loaded_at = 0.0

    def get_snapshot(self, keys: list[str] | None = None) -> ConfigSnapshot:
        """설정 스냅숏(요청 키가 표에 없으면 일시 불가)."""
        snapshot = self._current()
        if keys:
            missing = [k for k in keys if k not in snapshot.values]
            if missing:
                raise DependencyUnavailableError(f"config keys missing: {', '.join(missing)}")
            return ConfigSnapshot(snapshot.version, {k: snapshot.values[k] for k in keys})
        return snapshot

    def _current(self) -> ConfigSnapshot:
        """캐시 또는 새로 읽은 스냅숏."""
        with self._lock:
            if self._cached is not None and time.monotonic() - self._loaded_at < self._ttl:
                return self._cached
            try:
                self._cached = self._read()
                self._loaded_at = time.monotonic()
            except Exception as exc:
                if self._cached is None:
                    raise DependencyUnavailableError("config store unavailable") from exc
            return self._cached

    def _read(self) -> ConfigSnapshot:
        """표 읽기."""
        values: dict[str, Any] = {}
        version = 0
        with self._uow.connection() as conn:
            for key, value, row_version in conn.execute(
                text("SELECT config_key, config_value, config_version FROM config_entry")
            ).fetchall():
                values[key] = json_load(value)
                version = max(version, int(row_version))
        return ConfigSnapshot(version, values)
