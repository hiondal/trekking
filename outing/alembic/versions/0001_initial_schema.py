"""나들이 서비스 표 20개(outing-schema.md 2~7절).

Revision ID: outing_0001
Revises:
"""

from pathlib import Path

from alembic import op

revision = "outing_0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA_SQL = Path(__file__).resolve().parent.parent / "sql" / "0001_schema.sql"

TABLES = [
    "admin_action_log", "location_audit", "location_point", "processed_event", "outbox", "point_summary",
    "point_entry", "cheer", "course_like", "survey_answer", "outing_photo", "outing_review", "outing_record",
    "schedule_job", "rest_signal", "rest_alert", "outing_rest", "participant_pause_window", "outing_participant",
    "outing",
]


def statements(sql_text: str) -> list[str]:
    """주석 줄을 빼고 세미콜론 줄 끝 기준으로 실행 단위를 나눔."""
    lines = [line for line in sql_text.splitlines() if not line.lstrip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";\n") if part.strip().rstrip(";")]


def upgrade() -> None:
    """표 · 트리거 생성."""
    for statement in statements(SCHEMA_SQL.read_text(encoding="utf-8")):
        op.execute(statement.rstrip(";"))


def downgrade() -> None:
    """표 삭제(트리거는 표와 함께 사라짐)."""
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
