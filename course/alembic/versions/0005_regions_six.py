"""지역(권역) 4개 → 6개(I-09, 사용자 결정 '권역수는 6개로'). 화면 시안 08 기준.

- 기존 코드 4개는 유지(코스 · 부부 입력이 참조), SEOUL-NORTHEAST 이름만 '서울 동부'로
- 새 코드 GYEONGGI-SOUTH(경기 남부) · INCHEON-GYEONGGI-WEST(인천 · 경기 서부)와 날씨 격자 추가
- 설정 표 regions 값이 이전 시드 그대로일 때만 바꿔 운영 변경은 보존하고, 바꾼 경우 ConfigChanged 안쪽 사건을 적어
  작업자가 설정 묶음 새 판을 발행하게 함

Revision ID: 0005
Revises: 0004
"""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SEED_DIR = Path(__file__).resolve().parents[2] / "seed"
KEY = "regions"
NEW_CODES = ("GYEONGGI-SOUTH", "INCHEON-GYEONGGI-WEST")
PREVIOUS = [
    {"region_code": "SEOUL-NORTH", "label": "서울 북부"},
    {"region_code": "SEOUL-NORTHEAST", "label": "서울 동북권"},
    {"region_code": "SEOUL-SOUTH", "label": "서울 남부"},
    {"region_code": "GYEONGGI-NORTH", "label": "경기 북부"},
]


def _seed_regions() -> list:
    return json.loads((SEED_DIR / "config_entries.json").read_text(encoding="utf-8"))[KEY]


def _replace(current: list, new: list) -> None:
    """설정 표 값이 current와 같을 때만 new로 바꾸고 설정 묶음 재발행 사건을 적음."""
    bind = op.get_bind()
    row = bind.execute(sa.text("SELECT config_value FROM config_entry WHERE config_key = :k"), {"k": KEY}).first()
    if row is None or json.loads(row[0]) != current:
        return
    bind.execute(
        sa.text("UPDATE config_entry SET config_value = :v WHERE config_key = :k"),
        {"k": KEY, "v": json.dumps(new, ensure_ascii=False)},
    )
    bind.execute(
        sa.text(
            "INSERT INTO outbox (event_id, event_type, schema_version, occurred_at, channel, payload) "
            "VALUES (:id, 'ConfigChanged', 1, :at, 'INNER_EVENT', :p)"
        ),
        {"id": str(uuid.uuid4()), "at": datetime.now(UTC).replace(tzinfo=None), "p": json.dumps({"keys": [KEY]})},
    )


def upgrade() -> None:
    """새 권역 날씨 격자(이미 있으면 건너뜀) → 설정 표 regions 6개."""
    grids = json.loads((SEED_DIR / "weather_grid.json").read_text(encoding="utf-8"))
    for grid in (g for g in grids if g["region_code"] in NEW_CODES):
        op.get_bind().execute(
            sa.text("INSERT IGNORE INTO weather_grid (region_code, grid_x, grid_y) VALUES (:r, :x, :y)"),
            {"r": grid["region_code"], "x": grid["grid_x"], "y": grid["grid_y"]},
        )
    _replace(PREVIOUS, _seed_regions())


def downgrade() -> None:
    """regions 4개로 되돌리고, 코스가 없는 새 권역 격자만 지움."""
    _replace(_seed_regions(), PREVIOUS)
    for code in NEW_CODES:
        op.get_bind().execute(
            sa.text(
                "DELETE FROM weather_grid WHERE region_code = :r "
                "AND NOT EXISTS (SELECT 1 FROM course WHERE course.region_code = :r)"
            ),
            {"r": code},
        )
