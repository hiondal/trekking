"""작업자 · 정기 작업 주기 설정 시드 추가(seed/config_entries.json 중 새 키만, 기존 값은 보존).

Revision ID: 0003
Revises: 0002
"""

import json
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SEED_FILE = Path(__file__).resolve().parents[2] / "seed" / "config_entries.json"
KEYS = ("worker_settings", "scheduled_jobs")


def upgrade() -> None:
    """작업자 주기 설정 2개 키를 넣음(이미 있으면 건너뜀)."""
    entries = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    for key in KEYS:
        op.get_bind().execute(
            sa.text("INSERT IGNORE INTO config_entry (config_key, config_value) VALUES (:k, :v)"),
            {"k": key, "v": json.dumps(entries[key], ensure_ascii=False)},
        )


def downgrade() -> None:
    """추가한 2개 키를 지움."""
    for key in KEYS:
        op.get_bind().execute(sa.text("DELETE FROM config_entry WHERE config_key = :k"), {"k": key})
