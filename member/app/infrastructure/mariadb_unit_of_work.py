"""MariaDB 작업 단위(UnitOfWorkPort 구현)."""
from contextlib import AbstractContextManager

from app.application.ports import UnitOfWorkPort
from app.infrastructure.database import DbSessionContext


class MariaDbUnitOfWork(UnitOfWorkPort):
    """같은 DbSessionContext를 쓰는 저장소들을 한 트랜잭션으로 묶음."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    def transaction(self) -> AbstractContextManager[None]:
        """with 블록 동안 하나의 DB 트랜잭션을 엶. 예외면 되돌리고 정상 종료면 확정함."""
        return self._context.transaction()
