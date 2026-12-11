"""SQLAlchemy 엔진 · 세션 팩토리와 트랜잭션 문맥(MariaDB)."""
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.settings import Settings


def create_database_url(settings: Settings, *, migration: bool = False) -> URL:
    """환경변수 설정으로 SQLAlchemy 연결 URL을 만듦.

    방법: 비밀번호 특수문자가 깨지지 않도록 문자열 조합 대신 URL.create를 사용함.
    인자: migration이 True면 DDL 권한이 있는 마이그레이션 계정을 씀(Alembic 전용).
    """
    if migration:
        if settings.db_migration_user is None or settings.db_migration_password is None:
            raise ValueError("DB_MIGRATION_USER · DB_MIGRATION_PASSWORD가 필요함")
        user, password = settings.db_migration_user, settings.db_migration_password.get_secret_value()
    else:
        user, password = settings.db_user, settings.db_password.get_secret_value()
    return URL.create("mysql+pymysql", username=user, password=password, host=settings.db_host,
                      port=settings.db_port, database=settings.db_name, query={"charset": "utf8mb4"})


def create_engine_for(settings: Settings) -> Engine:
    """커넥션 풀을 가진 엔진을 만듦. 연결마다 세션 시간대를 UTC로 고정함(H-14)."""
    engine = create_engine(create_database_url(settings), pool_pre_ping=True, pool_recycle=1800)

    @event.listens_for(engine, "connect")
    def _set_utc(dbapi_connection, _record) -> None:  # noqa: ANN001
        """연결 직후 시간대를 UTC로 맞춤(시각 칸은 모두 UTC 저장)."""
        cursor = dbapi_connection.cursor()
        cursor.execute("SET time_zone = '+00:00'")
        cursor.close()

    return engine


class DbSessionContext:
    """저장소들이 함께 쓰는 세션 공급기. 트랜잭션 안이면 같은 세션을, 밖이면 한 번 쓰고 확정하는 세션을 줌."""

    def __init__(self, factory: sessionmaker[Session]):
        self._factory = factory
        self._current: ContextVar[Session | None] = ContextVar("member_db_session", default=None)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """현재 트랜잭션 세션을 돌려줌. 트랜잭션 밖이면 새 세션을 열고 블록 종료 시 확정함."""
        current = self._current.get()
        if current is not None:
            yield current
            return
        with self._factory.begin() as session:
            yield session

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """한 트랜잭션을 엶. 이미 열려 있으면 바깥 트랜잭션에 합류하고, 예외면 바깥에서 되돌림."""
        if self._current.get() is not None:
            yield
            return
        with self._factory.begin() as session:
            token = self._current.set(session)
            try:
                yield
            finally:
                self._current.reset(token)


def affected_rows(result: Any) -> int:
    """DML 실행 결과에서 영향받은 행 수를 반환함(SQLAlchemy 결과 형식이 DML 전용 속성을 타입에 싣지 않아 한곳에서 변환)."""
    return int(getattr(result, "rowcount", 0) or 0)
