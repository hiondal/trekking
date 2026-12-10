"""ConfigPort 구현(서비스 DB 설정 표 service_config, C-11 · External Configuration Store)."""
import json
import logging
import threading
import time
from datetime import UTC, datetime

from sqlalchemy import text

from app.application.models import AiRecommendError, ConfigSnapshot
from app.application.ports import ConfigPort
from app.infrastructure.mariadb_unit_of_work import SessionFactory

logger = logging.getLogger(__name__)


class ConfigStoreReader(ConfigPort):
    """설정 표 전체를 읽어 프로세스 안에 cache_ttl_seconds 동안 둠(운영 중 값 변경이 TTL 안에 반영됨).

    읽기에 실패하면 마지막 값을 쓰고, 한 번도 못 읽었으면 AiRecommendError(DB_UNAVAILABLE, 503).
    """

    def __init__(self, client_factory: SessionFactory, cache_ttl_seconds: int) -> None:
        self._client_factory = client_factory
        self._cache_ttl_seconds = cache_ttl_seconds
        self._last_snapshot: ConfigSnapshot | None = None
        self._loaded_monotonic = 0.0
        self._lock = threading.Lock()

    def get_snapshot(self, keys: list[str]) -> ConfigSnapshot:
        """요청 키 값 묶음. 예외: 키가 표에 없으면 AiRecommendError(INTERNAL_ERROR, 500)."""
        snapshot = self._load()
        missing = [key for key in keys if key not in snapshot.values]
        if missing:
            raise AiRecommendError("INTERNAL_ERROR", f"설정 표에 키 없음: {', '.join(missing)}", 500)
        return ConfigSnapshot(version=snapshot.version, values={key: snapshot.values[key] for key in keys},
                              loaded_at=snapshot.loaded_at)

    def _load(self) -> ConfigSnapshot:
        with self._lock:
            fresh = time.monotonic() - self._loaded_monotonic < self._cache_ttl_seconds
            if self._last_snapshot is not None and fresh:
                return self._last_snapshot
            try:
                with self._client_factory() as conn:
                    rows = conn.execute(text("SELECT config_key, config_value, config_version FROM service_config"))
                    values: dict[str, object] = {}
                    version = 0
                    for row in rows:
                        raw = row.config_value
                        values[row.config_key] = json.loads(raw) if isinstance(raw, str | bytes) else raw
                        version = max(version, int(row.config_version))
            except AiRecommendError:
                if self._last_snapshot is None:
                    raise
                logger.warning("설정 표 읽기 실패: 마지막 값 사용")
                return self._last_snapshot
            self._last_snapshot = ConfigSnapshot(version=version, values=values, loaded_at=datetime.now(UTC))
            self._loaded_monotonic = time.monotonic()
            return self._last_snapshot
