"""설정 표 + 시드, 나들이 시작자 칸, 표 단위 권한 나눔.

Revision ID: outing_0002
Revises: outing_0001

- config_entry: 설정 묶음(코드에 값 없음). 시드 값은 userstory 10.1 권고값(가정)이며 운영 중 표를 바꿔 조정함
- outing.starter_person_id: 함께 시작을 누른 사람(수락 대기 판단용)
- 권한: 런타임 계정의 DB 단위 권한을 거두고 표 단위로 다시 부여, 위치 점은 위치 전용 계정에만 부여,
  확인자료 · 운영자 조작 기록은 런타임 계정에 SELECT · INSERT만 부여(덧붙이기 전용)
"""

import json

import sqlalchemy as sa
from alembic import op

from app.infrastructure.settings import load_settings

revision = "outing_0002"
down_revision = "outing_0001"
branch_labels = None
depends_on = None

CONFIG_SEED: dict[str, object] = {
    "rest_signal.bundle_seconds": 60,
    "rest_alert.reminder_minutes": 5,
    "inactivity.check_minutes": 60,
    "inactivity.stop_after_minutes": 10,
    "separation.correction_meters": 300,
    "separation.max_point_age_seconds": 180,
    "location.interval_seconds": 30,
    "location.accuracy_limit_meters": 50,
    "location.retention_days": 90,
    "location.memory_map_retention_days": 365,
    "location.delete_batch_size": 1000,
    "location.partition_months_ahead": 3,
    "cheer.open_interval_minutes": 20,
    "cheer.pending_limit": 3,
    "cheer.preset_phrases": {
        "P1": "천천히 쉬어 가세요",
        "P2": "오늘도 함께 걸어서 좋아요",
        "P3": "물 한 모금 드시고 가세요",
    },
    "point.child_cheer": 10,
    "point.walk_review": 5,
    "point.photo": 5,
    "point.outing_cap": 30,
    "photo.max_per_outing": 20,
    "photo.max_bytes": 10485760,
    "photo.upload_url_ttl_seconds": 300,
    "photo.view_url_ttl_seconds": 600,
    "notification.poll_interval_seconds": 5,
    "survey.reminder_minutes": 30,
    "result.retry_after_seconds": 3,
    "outbox.max_attempts": 5,
    "outbox.sent_retention_days": 7,
    "outbox.failed_retention_days": 30,
    "processed_event.retention_days": 30,
    "schedule.closed_retention_days": 30,
    "worker.batch_size": 50,
    "worker.idle_seconds": 1,
    "queue.wait_seconds": 5,
}

LOCATION_PRIVILEGES = "SELECT, INSERT, UPDATE, DELETE, ALTER, CREATE, DROP"
APPEND_ONLY_TABLES = ["location_audit", "admin_action_log"]
NO_SUCH_GRANT = 1141


def _app_tables(conn: sa.Connection) -> list[str]:
    """런타임 계정이 DML을 받을 표(위치 점 · 덧붙이기 전용 표 제외)."""
    rows = conn.execute(sa.text("SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE()"))
    excluded = {"location_point", *APPEND_ONLY_TABLES}
    return sorted(str(r[0]) for r in rows if str(r[0]) not in excluded and str(r[0]) != "alembic_version")


def upgrade() -> None:
    """설정 표 · 시작자 칸 · 권한."""
    op.execute(
        "CREATE TABLE IF NOT EXISTS config_entry ("
        " config_key VARCHAR(64) NOT NULL COMMENT '설정 키',"
        " config_value JSON NOT NULL COMMENT '설정 값',"
        " config_version INT NOT NULL DEFAULT 1 COMMENT '설정 판 번호',"
        " updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '바꾼 시각(UTC)',"
        " PRIMARY KEY (config_key)"
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='설정 묶음'"
    )
    for key, value in CONFIG_SEED.items():
        op.get_bind().execute(
            sa.text("INSERT IGNORE INTO config_entry (config_key, config_value, config_version) VALUES (:k, :v, 1)"),
            {"k": key, "v": json.dumps(value, ensure_ascii=False)},
        )
    op.execute(
        "ALTER TABLE outing ADD COLUMN IF NOT EXISTS starter_person_id VARCHAR(64) NOT NULL DEFAULT '' "
        "COMMENT '함께 시작을 누른 사람' AFTER last_correction_at"
    )
    op.execute("ALTER TABLE outing ALTER COLUMN starter_person_id DROP DEFAULT")

    settings = load_settings()
    database = settings.db_name
    conn = op.get_bind()
    app_user, location_user = settings.db_user, settings.location_db_user
    try:
        op.execute(f"REVOKE SELECT, INSERT, UPDATE, DELETE, EXECUTE ON `{database}`.* FROM '{app_user}'@'%'")
    except sa.exc.OperationalError as exc:
        if exc.orig is None or exc.orig.args[0] != NO_SUCH_GRANT:  # 이미 DB 단위 권한이 없으면 건너뜀
            raise
    for table in _app_tables(conn):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON `{database}`.`{table}` TO '{app_user}'@'%'")
    for table in APPEND_ONLY_TABLES:
        op.execute(f"GRANT SELECT, INSERT ON `{database}`.`{table}` TO '{app_user}'@'%'")
    op.execute(f"GRANT {LOCATION_PRIVILEGES} ON `{database}`.`location_point` TO '{location_user}'@'%'")


def downgrade() -> None:
    """설정 표 · 시작자 칸 제거(권한은 DB 단위로 되돌림)."""
    settings = load_settings()
    for table in _app_tables(op.get_bind()):
        op.execute(f"REVOKE ALL PRIVILEGES ON `{settings.db_name}`.`{table}` FROM '{settings.db_user}'@'%'")
    for table in APPEND_ONLY_TABLES:
        op.execute(f"REVOKE ALL PRIVILEGES ON `{settings.db_name}`.`{table}` FROM '{settings.db_user}'@'%'")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON `{settings.db_name}`.* TO '{settings.db_user}'@'%'")
    op.execute("ALTER TABLE outing DROP COLUMN starter_person_id")
    op.execute("DROP TABLE IF EXISTS config_entry")
