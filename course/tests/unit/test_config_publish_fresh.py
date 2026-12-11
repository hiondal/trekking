"""설정 묶음 발행은 프로세스 안 설정 캐시가 아닌 설정 표의 최신 값을 써야 함(I-09에서 확인한 결함).

작업자가 60초 캐시를 쥔 채 ConfigChanged를 받으면 바뀌기 전 값으로 새 판을 발행했고,
그 뒤 다시 발행할 계기가 없어 화면이 예전 지역 · 설문을 계속 받았음.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from app.application.models.records import StoredBundle
from app.application.services.bundle_service import BundleService
from app.infrastructure.config_store_reader import ConfigStoreReader

SEED = json.loads((Path(__file__).resolve().parents[2] / "seed" / "config_entries.json").read_text("utf-8"))
OLD_REGIONS = [{"region_code": "SEOUL-NORTH", "label": "서울 북부"}]


class RecordingStorage:
    def __init__(self):
        self.files: dict[str, bytes] = {}

    def put(self, path, data, cache_control):
        self.files[path] = data
        return StoredBundle(path=path, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data))

    def read(self, path):
        return self.files.get(path)

    def invalidate(self, paths):
        return None


class StaleCacheConfig:
    """캐시 값(예전 지역 1개)과 표의 최신 값(시드 6개)이 다른 설정 포트."""

    def get_snapshot(self):
        return {**SEED, "regions": OLD_REGIONS}

    def get_fresh_snapshot(self):
        return dict(SEED)


class FixedClock:
    def now(self):
        return datetime(2026, 12, 12, tzinfo=UTC)


def test_publish_config_uses_fresh_values_not_process_cache():
    storage = RecordingStorage()
    service = BundleService(None, None, storage, None, None, None, FixedClock(), StaleCacheConfig())
    version = service.publish_config()
    manifest = json.loads(storage.files["bundles/manifest.json"])
    document = json.loads(storage.files[manifest["config"]["path"]])
    assert version == 1
    assert document["regions"] == SEED["regions"]
    assert len(document["regions"]) == 6


class CountingReader(ConfigStoreReader):
    def __init__(self):
        super().__init__(engine=None, ttl_seconds=3600)
        self.value = {"regions": OLD_REGIONS}
        self.reads = 0

    def _read(self):
        self.reads += 1
        return dict(self.value)


def test_fresh_snapshot_rereads_table_and_refreshes_cache():
    reader = CountingReader()
    assert reader.get_snapshot()["regions"] == OLD_REGIONS
    reader.value = {"regions": SEED["regions"]}
    assert reader.get_snapshot()["regions"] == OLD_REGIONS  # 캐시 기한 안
    assert reader.get_fresh_snapshot()["regions"] == SEED["regions"]
    assert reader.get_snapshot()["regions"] == SEED["regions"]  # 새로 읽은 값으로 캐시 갱신
    assert reader.reads == 2
