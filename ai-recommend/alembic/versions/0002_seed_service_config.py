"""설정 표 시드(출발값 · 가정, seed/config_entries.json). 이미 있는 값은 덮어쓰지 않음(운영 변경 보존).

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

SEED_FILE = Path(__file__).resolve().parents[2] / "seed" / "config_entries.json"


def _entries() -> dict[str, object]:
    """'_'로 시작하는 설명 칸을 뺀 키별 값."""
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return {key: value for key, value in data.items() if not key.startswith("_")}


def upgrade() -> None:
    """키별 값을 넣음."""
    connection = op.get_bind()
    for key, value in _entries().items():
        connection.execute(
            sa.text("INSERT IGNORE INTO service_config (config_key, config_value) VALUES (:k, :v)"),
            {"k": key, "v": json.dumps(value, ensure_ascii=False)},
        )


def downgrade() -> None:
    """시드한 키를 지움."""
    connection = op.get_bind()
    for key in _entries():
        connection.execute(sa.text("DELETE FROM service_config WHERE config_key = :k"), {"k": key})
