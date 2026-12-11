"""회원 서비스 스키마 15개 표 생성(docs/design/database/member-schema.md 기준)."""
import re
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_SQL_FILE = Path(__file__).with_name("0001_member_schema.sql")
_TABLES = ["audit_log", "child_connection", "child_link_key", "consent_record", "consent_terms", "couple", "device",
           "outbox", "person", "processed_event", "rights_request", "sms_log", "verification_code",
           "visibility_setting", "child"]


def upgrade() -> None:
    """SQL 파일의 문장을 하나씩 실행함(주석 줄 제외, 문장 끝 세미콜론 기준)."""
    text = "\n".join(line for line in _SQL_FILE.read_text(encoding="utf-8").splitlines()
                     if not line.strip().startswith("--"))
    for statement in re.split(r";\s*\n", text):
        if statement.strip():
            op.execute(statement.strip())


def downgrade() -> None:
    """표를 외래키 순서에 맞춰 지움(개발 환경 되돌리기 전용)."""
    op.execute("SET FOREIGN_KEY_CHECKS = 0")
    for table in _TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("SET FOREIGN_KEY_CHECKS = 1")
