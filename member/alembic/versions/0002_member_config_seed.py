"""설정 표(member_config) 생성과 정책 · 문구 · 동의 약관 시드 적재(seed/*.json)."""
import json
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_SEED_DIR = Path(__file__).resolve().parents[2] / "seed"


def upgrade() -> None:
    """member_config 표를 만들고 시드 값을 넣음. 약관 시행 시각은 적용 시점(UTC)으로 둠."""
    op.execute("""
        CREATE TABLE IF NOT EXISTS member_config (
          config_key   VARCHAR(100) CHARACTER SET ascii NOT NULL COMMENT '설정 키',
          config_value VARCHAR(2000) NOT NULL COMMENT '설정 값',
          description  VARCHAR(200) NULL COMMENT '설명',
          PRIMARY KEY (config_key)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='회원 설정 표(정책 숫자 · 문구 틀)'
    """)
    bind = op.get_bind()
    config = json.loads((_SEED_DIR / "config.json").read_text(encoding="utf-8"))
    for key, (value, description) in config.items():
        bind.execute(sa.text("INSERT IGNORE INTO member_config (config_key, config_value, description) "
                             "VALUES (:k, :v, :d)"), {"k": key, "v": value, "d": description})
    terms = json.loads((_SEED_DIR / "consent_terms.json").read_text(encoding="utf-8"))
    for item in terms:
        bind.execute(sa.text(
            "INSERT IGNORE INTO consent_terms (consent_type, version, title, summary, document_url, effective_at) "
            "VALUES (:consent_type, :version, :title, :summary, :document_url, UTC_TIMESTAMP(6))"), item)


def downgrade() -> None:
    """시드한 약관과 설정 표를 지움."""
    op.execute("DELETE FROM consent_terms WHERE version = '2026.12-v1'")
    op.execute("DROP TABLE IF EXISTS member_config")
