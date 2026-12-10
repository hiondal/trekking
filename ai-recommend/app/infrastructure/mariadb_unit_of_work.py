"""MariaDB 연결 · 트랜잭션 묶음(UnitOfWorkPort 구현)과 시각 변환 도우미."""
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from sqlalchemy import URL, Connection, Engine, create_engine
from sqlalchemy.exc import InterfaceError, OperationalError

from app.application.models import AiRecommendError
from app.application.ports import UnitOfWorkPort

SessionFactory = Callable[[], AbstractContextManager[Connection]]


def build_engine(host: str, port: int, database: str, user: str, password: str, pool_size: int) -> Engine:
    """PyMySQL 엔진을 만듦. 세션 시간대를 UTC로 고정함(DATETIME 칸은 모두 UTC 저장, H-14)."""
    url = URL.create("mysql+pymysql", username=user, password=password, host=host, port=port, database=database,
                     query={"charset": "utf8mb4"})
    return create_engine(url, pool_size=pool_size, pool_pre_ping=True, pool_recycle=1800,
                         connect_args={"init_command": "SET time_zone = '+00:00'", "connect_timeout": 5})


def to_db_time(value: datetime) -> datetime:
    """시간대 있는 시각을 UTC 기준 시간대 없는 값으로 바꿈(DATETIME(6) 저장용)."""
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def from_db_time(value: datetime | None) -> datetime | None:
    """DB의 UTC 시각에 시간대(UTC)를 붙임."""
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class MariaDbUnitOfWork(UnitOfWorkPort):
    """with 블록 안의 저장소가 같은 연결을 쓰게 함. 중첩 호출은 바깥 트랜잭션에 합류함.

    연결은 ContextVar에 두어 작업자 스레드마다 따로 씀. 연결 실패는 AiRecommendError(DB_UNAVAILABLE, 503).
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._current: ContextVar[Connection | None] = ContextVar("ai_recommend_connection", default=None)

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        if self._current.get() is not None:
            yield
            return
        try:
            context = self._engine.begin()
            connection = context.__enter__()
        except (OperationalError, InterfaceError) as error:
            raise AiRecommendError("DB_UNAVAILABLE", "DB에 연결할 수 없음", 503) from error
        token = self._current.set(connection)
        try:
            yield
        except BaseException as error:
            self._current.reset(token)
            context.__exit__(type(error), error, error.__traceback__)
            if isinstance(error, (OperationalError, InterfaceError)):
                raise AiRecommendError("DB_UNAVAILABLE", "DB 처리 중 연결 오류", 503) from error
            raise
        else:
            self._current.reset(token)
            try:
                context.__exit__(None, None, None)
            except (OperationalError, InterfaceError) as error:
                raise AiRecommendError("DB_UNAVAILABLE", "DB 커밋 실패", 503) from error

    def transaction(self) -> AbstractContextManager[None]:
        """정상 종료면 커밋, 예외면 롤백 후 예외를 그대로 올림."""
        return self._transaction()

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        current = self._current.get()
        if current is not None:
            yield current
            return
        try:
            with self._engine.begin() as connection:
                yield connection
        except (OperationalError, InterfaceError) as error:
            raise AiRecommendError("DB_UNAVAILABLE", "DB에 연결할 수 없음", 503) from error

    def connection(self) -> AbstractContextManager[Connection]:
        """저장소용 연결. 트랜잭션 안이면 그 연결, 밖이면 짧은 단독 트랜잭션 연결을 줌."""
        return self._connection()
