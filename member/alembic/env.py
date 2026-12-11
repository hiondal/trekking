"""Alembic 실행 환경: 마이그레이션 전용 계정(DB_MIGRATION_USER)으로 접속해 SQL 마이그레이션을 적용함."""
from sqlalchemy import create_engine, pool

from alembic import context
from app.infrastructure.database import create_database_url
from app.infrastructure.settings import load_settings

config = context.config


def run_migrations_online() -> None:
    """환경변수 설정으로 엔진을 만들고 마이그레이션을 한 트랜잭션 단위로 적용함."""
    url = create_database_url(load_settings(), migration=True)
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
