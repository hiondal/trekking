"""Alembic 실행 환경. 마이그레이션 계정(DB_MIGRATION_USER)으로 연결해 DDL을 적용함.

ORM 메타데이터 없이 SQL 마이그레이션을 씀.
"""

from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from alembic import context
from app.infrastructure.settings import load_migration_settings


def _url() -> URL:
    """환경변수 설정으로 마이그레이션 연결 URL을 만듦. 비밀번호 특수문자는 URL.create가 처리함."""
    settings = load_migration_settings()
    return URL.create(
        "mysql+pymysql",
        username=settings.db_migration_user,
        password=settings.db_migration_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": "utf8mb4"},
    )


def run_migrations_online() -> None:
    """DB에 연결해 마이그레이션을 실행함. 세션 시간대는 UTC로 맞춤(시각 칼럼은 UTC 저장)."""
    engine = create_engine(_url())
    with engine.connect() as connection:
        connection.exec_driver_sql("SET time_zone = '+00:00'")
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()  # MariaDB는 DDL이 트랜잭션이 아니라 시드 INSERT를 명시 커밋해야 반영됨


run_migrations_online()
