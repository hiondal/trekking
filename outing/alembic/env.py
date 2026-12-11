"""Alembic 환경: 마이그레이션 전용 계정(DB_MIGRATION_USER)으로 접속, 접속 정보는 환경변수에서만 읽음."""

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from app.infrastructure.settings import load_settings


# 다른 서비스 마이그레이션과 판 번호가 섞이지 않도록 서비스 전용 판 기록 표를 씀
VERSION_TABLE = "alembic_version_outing"


def _url() -> URL:
    """마이그레이션 계정 접속 주소(비밀번호의 특수문자는 URL 객체가 처리)."""
    settings = load_settings()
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
    """연결을 열어 마이그레이션 실행."""
    engine = create_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None, version_table=VERSION_TABLE)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()
