"""설정 표(member_config) 읽기 어댑터. 프로세스 안 캐시를 기한 동안 재사용함."""
import time

from sqlalchemy import select

from app.application.models.policy import ConfigSnapshot
from app.application.ports import ConfigPort
from app.infrastructure.database import DbSessionContext
from app.infrastructure.orm_models import ConfigRow


class ConfigStoreReader(ConfigPort):
    """ConfigPort를 member_config 표 전체 읽기 + TTL 캐시로 구현함."""

    def __init__(self, context: DbSessionContext, ttl_seconds: int):
        self._context = context
        self._ttl = ttl_seconds
        self._cached: ConfigSnapshot | None = None
        self._loaded_at = 0.0

    def get_snapshot(self) -> ConfigSnapshot:
        """캐시 기한 안이면 캐시를, 아니면 DB에서 다시 읽어 반환함."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._ttl:
            return self._cached
        with self._context.session() as session:
            rows = session.execute(select(ConfigRow.config_key, ConfigRow.config_value)).all()
        self._cached = ConfigSnapshot(values={key: value for key, value in rows})
        self._loaded_at = time.monotonic()
        return self._cached
