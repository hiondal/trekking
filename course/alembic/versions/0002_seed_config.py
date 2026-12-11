"""설정 표 · 지역 날씨 격자 시드(합성 가정값, seed/*.json). 이미 있는 값은 덮어쓰지 않음(운영 변경 보존).

Revision ID: 0002
Revises: 0001
"""

import json
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SEED_DIR = Path(__file__).resolve().parents[2] / "seed"


def upgrade() -> None:
    """seed/config_entries.json의 키별 값과 seed/weather_grid.json의 지역 격자를 넣음."""
    connection = op.get_bind()
    entries = json.loads((SEED_DIR / "config_entries.json").read_text(encoding="utf-8"))
    for key, value in entries.items():
        connection.execute(
            sa.text("INSERT IGNORE INTO config_entry (config_key, config_value) VALUES (:k, :v)"),
            {"k": key, "v": json.dumps(value, ensure_ascii=False)},
        )
    for grid in json.loads((SEED_DIR / "weather_grid.json").read_text(encoding="utf-8")):
        connection.execute(
            sa.text("INSERT IGNORE INTO weather_grid (region_code, grid_x, grid_y) VALUES (:r, :x, :y)"),
            {"r": grid["region_code"], "x": grid["grid_x"], "y": grid["grid_y"]},
        )


def downgrade() -> None:
    """시드한 설정 · 격자 행을 지움."""
    connection = op.get_bind()
    entries = json.loads((SEED_DIR / "config_entries.json").read_text(encoding="utf-8"))
    for key in entries:
        connection.execute(sa.text("DELETE FROM config_entry WHERE config_key = :k"), {"k": key})
