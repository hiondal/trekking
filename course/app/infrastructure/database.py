"""MariaDB 연결 · 작업 단위 · 시각 변환 도우미(SQLAlchemy Core, 동기)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import URL, Connection
from sqlalchemy.exc import SQLAlchemyError

from app.application.ports import DatabaseHealthPort, UnitOfWorkPort


def create_db_engine(host: str, port: int, database: str, user: str, password: str, pool_size: int) -> Engine:
    """런타임 계정 엔진을 만듦.

    방법: 비밀번호 특수문자는 URL.create로 안전하게 조립함. 연결마다 세션 시간대를 UTC로 맞춤(H-14).
    """
    url = URL.create(
        "mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
        query={"charset": "utf8mb4"},
    )
    engine = create_engine(url, pool_pre_ping=True, pool_size=pool_size, pool_recycle=1800)

    @event.listens_for(engine, "connect")
    def _set_utc(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("SET time_zone = '+00:00'")
        cursor.close()

    return engine


class MariaDbUnitOfWork(UnitOfWorkPort):
    """트랜잭션 연결을 문맥 변수에 두고 저장소들이 같은 연결을 쓰게 함."""

    def __init__(self, engine: Engine):
        self._engine = engine
        self._current: ContextVar[Connection | None] = ContextVar(f"course_uow_{id(self)}", default=None)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """트랜잭션을 엶. 이미 열려 있으면 바깥 트랜잭션에 합류함."""
        if self._current.get() is not None:
            yield
            return
        with self._engine.begin() as conn:
            token = self._current.set(conn)
            try:
                yield
            finally:
                self._current.reset(token)

    def connection(self) -> Connection:
        """현재 트랜잭션 연결. 예외: 트랜잭션 밖에서 부르면 RuntimeError(서비스 계약 위반)."""
        conn = self._current.get()
        if conn is None:
            raise RuntimeError("UnitOfWork 트랜잭션 밖에서 저장소를 호출함")
        return conn


class SqlRepository:
    """저장소 공통 부모: 현재 트랜잭션 연결로 SQL을 실행함."""

    def __init__(self, uow: MariaDbUnitOfWork):
        self._uow = uow

    def _exec(self, sql: str, params: dict[str, Any] | None = None) -> Any:
        return self._uow.connection().execute(text(sql), params or {})

    def _rows(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return [dict(r) for r in self._exec(sql, params).mappings().all()]

    def _row(self, sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        row = self._exec(sql, params).mappings().first()
        return dict(row) if row is not None else None


class MariaDbHealth(DatabaseHealthPort):
    """DB 연결 확인(/ready)."""

    def __init__(self, engine: Engine):
        self._engine = engine

    def is_reachable(self) -> bool:
        """SELECT 1이 되는지 확인함."""
        try:
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False


def to_db(value: datetime | None) -> datetime | None:
    """시간대 있는 시각 → DB 저장용 UTC 시각(시간대 정보 없음)."""
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("시간대 없는 시각은 저장하지 않음(UTC 혼동 방지)")
    return value.astimezone(UTC).replace(tzinfo=None)


def from_db(value: datetime | None) -> datetime | None:
    """DB UTC 시각 → 시간대 있는 UTC 시각."""
    return value.replace(tzinfo=UTC) if value is not None else None


def from_db_required(value: datetime) -> datetime:
    """NOT NULL 시각 칸 변환."""
    return value.replace(tzinfo=UTC)


def json_load(value: Any) -> Any:
    """MariaDB JSON 칸(LONGTEXT) 값을 해석함."""
    if value is None:
        return None
    return json.loads(value) if isinstance(value, (str, bytes)) else value


def json_dump(value: Any) -> str:
    """JSON 칸에 넣을 문자열."""
    return json.dumps(value, ensure_ascii=False, default=lambda v: v.isoformat() if isinstance(v, date) else str(v))
