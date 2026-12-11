"""MariaDB 권리 요청 저장소 어댑터."""
from sqlalchemy import select

from app.application.ports import RightsRequestRepositoryPort
from app.domain.entities import RightsRequest
from app.domain.enums import RightsRequestStatus, RightsRequestType
from app.infrastructure.database import DbSessionContext
from app.infrastructure.orm_models import RightsRequestRow


class MariaDbRightsRequestRepository(RightsRequestRepositoryPort):
    """RightsRequestRepositoryPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    @staticmethod
    def _request(row: RightsRequestRow) -> RightsRequest:
        return RightsRequest(
            request_id=row.request_id, person_id=row.person_id, couple_id=row.couple_id,
            requester_appellation=row.requester_appellation, requester_phone_masked=row.requester_phone_masked,
            request_type=RightsRequestType(row.request_type), status=RightsRequestStatus(row.status),
            received_at=row.received_at, due_date=row.due_date, memo=row.memo, resolved_at=row.resolved_at,
            resolver_id=row.resolver_id, resolution_note=row.resolution_note)

    def next_sequence(self, prefix: str) -> int:
        """그날 가장 큰 순번 + 1을 반환함. 같은 날 범위 행을 잠가 순번 중복을 막음."""
        with self._context.session() as session:
            last = session.execute(select(RightsRequestRow.request_id).where(
                RightsRequestRow.request_id.like(f"{prefix}%")).order_by(RightsRequestRow.request_id.desc())
                .limit(1).with_for_update()).scalar_one_or_none()
            return int(last[len(prefix):]) + 1 if last else 1

    def add(self, request: RightsRequest) -> None:
        """권리 요청 1건을 추가함."""
        with self._context.session() as session:
            session.add(RightsRequestRow(
                request_id=request.request_id, person_id=request.person_id, couple_id=request.couple_id,
                requester_appellation=request.requester_appellation,
                requester_phone_masked=request.requester_phone_masked, request_type=request.request_type.value,
                memo=request.memo, status=request.status.value, received_at=request.received_at,
                due_date=request.due_date))
            session.flush()

    def get(self, request_id: str, for_update: bool = False) -> RightsRequest | None:
        """권리 요청 1건을 조회함. for_update면 행을 잠금."""
        with self._context.session() as session:
            statement = select(RightsRequestRow).where(RightsRequestRow.request_id == request_id)
            row = session.execute(statement.with_for_update() if for_update else statement).scalar_one_or_none()
            return self._request(row) if row else None

    def list(self, status: RightsRequestStatus | None) -> list[RightsRequest]:
        """받은 시각 순으로 요청을 반환함(상태가 있으면 그 상태만)."""
        with self._context.session() as session:
            statement = select(RightsRequestRow)
            if status is not None:
                statement = statement.where(RightsRequestRow.status == status.value)
            rows = session.execute(statement.order_by(RightsRequestRow.received_at,
                                                      RightsRequestRow.request_id)).scalars().all()
            return [self._request(r) for r in rows]

    def update(self, request: RightsRequest) -> None:
        """처리 결과(상태 · 처리 시각 · 처리자 · 내용)를 저장함."""
        with self._context.session() as session:
            row = session.get(RightsRequestRow, request.request_id)
            if row is None:
                return
            row.status, row.resolved_at = request.status.value, request.resolved_at
            row.resolver_id, row.resolution_note = request.resolver_id, request.resolution_note
            session.flush()
