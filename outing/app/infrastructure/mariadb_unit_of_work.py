"""MariaDB 연결 · 트랜잭션 경계(현재 연결을 문맥 변수로 공유, 중첩은 SAVEPOINT)."""

import contextvars
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.engine import URL

from app.application.ports import HealthProbePort, UnitOfWorkPort


def create_mariadb_engine(host: str, port: int, database: str, user: str, password: str, pool_size: int) -> Engine:
    """PyMySQL 엔진. 연결 직후 세션 시간대를 UTC로 맞춤."""
    url = URL.create(
        "mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
        query={"charset": "utf8mb4"},
    )
    engine = create_engine(url, pool_size=pool_size, pool_pre_ping=True, pool_recycle=1800)

    @event.listens_for(engine, "connect")
    def _set_utc(dbapi_connection: Any, _record: Any) -> None:
        """세션 시간대 UTC 고정."""
        cursor = dbapi_connection.cursor()
        cursor.execute("SET time_zone = '+00:00'")
        cursor.close()

    return engine


class MariaDbUnitOfWork(UnitOfWorkPort):
    """엔진 1개의 트랜잭션 경계. 바깥 트랜잭션 안의 호출은 SAVEPOINT로 묶음."""

    def __init__(self, engine: Engine, name: str = "outing") -> None:
        self._engine = engine
        self._current: contextvars.ContextVar[Connection | None] = contextvars.ContextVar(f"uow_{name}", default=None)

    @property
    def engine(self) -> Engine:
        """엔진."""
        return self._engine

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """트랜잭션 시작 · 커밋 · 되돌림."""
        current = self._current.get()
        if current is not None:
            with current.begin_nested():
                yield
            return
        with self._engine.begin() as conn:
            token = self._current.set(conn)
            try:
                yield
            finally:
                self._current.reset(token)

    @contextmanager
    def connection(self) -> Iterator[Connection]:
        """현재 트랜잭션 연결, 없으면 읽기용 짧은 연결."""
        current = self._current.get()
        if current is not None:
            yield current
            return
        with self._engine.connect() as conn:
            yield conn
            conn.commit()


def to_db(moment: datetime | None) -> datetime | None:
    """UTC 시간대 시각을 DB용 시간대 없는 UTC로."""
    if moment is None:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone(UTC)
    return moment.replace(tzinfo=None)


def from_db(moment: datetime | None) -> datetime | None:
    """DB 시각(시간대 없는 UTC)을 UTC 시간대 시각으로."""
    if moment is None:
        return None
    return moment.replace(tzinfo=UTC)


def from_db_required(moment: datetime) -> datetime:
    """값이 반드시 있는 DB 시각 변환."""
    return moment.replace(tzinfo=UTC)


def json_dump(value: Any) -> str:
    """JSON 칸 문자열(한글 그대로)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_load(value: Any) -> Any:
    """JSON 칸 값 읽기(문자열 · bytes · 이미 풀린 값)."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        value = value.decode()
    if isinstance(value, str):
        return json.loads(value)
    return value


class MariaDbHealthProbe(HealthProbePort):
    """DB 연결 확인."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def ping(self) -> bool:
        """SELECT 1 성공 여부."""
        try:
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:  # noqa: BLE001 - 준비 확인은 실패 원인과 무관하게 DOWN
            return False
