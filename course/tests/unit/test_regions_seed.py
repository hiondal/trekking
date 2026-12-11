"""지역(권역) 6개 시드 시험(I-09, 사용자 결정 '권역수는 6개로'). 기준: 화면 시안 main.js REGIONS."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGIONS = json.loads((ROOT / "seed" / "config_entries.json").read_text("utf-8"))["regions"]
GRID = json.loads((ROOT / "seed" / "weather_grid.json").read_text("utf-8"))
PROTOTYPE_LABELS = ["서울 북부", "서울 동부", "서울 남부", "경기 북부", "경기 남부", "인천 · 경기 서부"]


def _migration():
    path = ROOT / "alembic" / "versions" / "0005_regions_six.py"
    spec = importlib.util.spec_from_file_location("m0005", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_six_regions_match_prototype_and_keep_existing_codes():
    assert [r["label"] for r in REGIONS] == PROTOTYPE_LABELS
    codes = [r["region_code"] for r in REGIONS]
    assert codes[:4] == ["SEOUL-NORTH", "SEOUL-NORTHEAST", "SEOUL-SOUTH", "GYEONGGI-NORTH"]
    assert codes[4:] == ["GYEONGGI-SOUTH", "INCHEON-GYEONGGI-WEST"]
    assert all(set(r) == {"region_code", "label"} for r in REGIONS)  # 명세 RegionOption 필드만


def test_every_region_has_weather_grid():
    assert {g["region_code"] for g in GRID} == {r["region_code"] for r in REGIONS}


def test_migration_0005_replaces_only_previous_seed():
    m = _migration()
    assert (m.revision, m.down_revision) == ("0005", "0004")
    assert [r["region_code"] for r in m.PREVIOUS] == [r["region_code"] for r in REGIONS[:4]]
    assert m.PREVIOUS[1]["label"] == "서울 동북권"
    assert m._seed_regions() == REGIONS
    assert set(m.NEW_CODES) == {"GYEONGGI-SOUTH", "INCHEON-GYEONGGI-WEST"}
