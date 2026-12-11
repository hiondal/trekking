"""LLM 차단기 상태 공유 표 + 지시문 판 reason-rag-v2 전환.

- llm_breaker_state: 작업자 프로세스 안 차단기의 상태를 API 지표(/internal/metrics)가 볼 수 있게 남기는 1행 표.
  2단계 Redis `ai:breaker:groq` Hash(cache-db-design.md 4.5)의 MVP DB 대체. 차단 판단은 계속 프로세스 안에서 함
- llm.prompt_version: 값이 아직 reason-rag-v1이면 v2로 바꿈(운영자가 다른 값으로 바꿔 둔 경우는 그대로)

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """표 생성 + 지시문 판 전환."""
    connection = op.get_bind()
    connection.execute(sa.text("""CREATE TABLE IF NOT EXISTS llm_breaker_state (
  breaker_key    VARCHAR(40)  NOT NULL COMMENT '차단기 키(groq)',
  state          ENUM('CLOSED','OPEN','HALF_OPEN') NOT NULL COMMENT '마지막으로 바뀐 상태',
  failure_count  INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '연속 실패 수',
  opened_at      DATETIME(6)  NULL     COMMENT '열린 시각(UTC)',
  open_until     DATETIME(6)  NULL     COMMENT '차단 끝 시각(UTC). 지나면 반열림으로 보임',
  reporter       VARCHAR(100) NOT NULL COMMENT '상태를 바꾼 프로세스(역할:호스트:pid)',
  updated_at     DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (breaker_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='LLM 차단기 상태 공유(작업자 쓰기 · API 지표 읽기). 부부 정보 없음'"""))
    connection.execute(sa.text(
        "UPDATE service_config SET config_value = JSON_QUOTE('reason-rag-v2'), config_version = config_version + 1"
        " WHERE config_key = 'llm.prompt_version' AND JSON_UNQUOTE(config_value) = 'reason-rag-v1'"))


def downgrade() -> None:
    """지시문 판을 v1로 되돌리고 표를 지움."""
    connection = op.get_bind()
    connection.execute(sa.text(
        "UPDATE service_config SET config_value = JSON_QUOTE('reason-rag-v1'), config_version = config_version + 1"
        " WHERE config_key = 'llm.prompt_version' AND JSON_UNQUOTE(config_value) = 'reason-rag-v2'"))
    connection.execute(sa.text("DROP TABLE IF EXISTS llm_breaker_state"))
