"""위치정보 확인자료 · 운영자 조작 기록(덧붙이기 전용, outing_app은 SELECT · INSERT만)."""

from sqlalchemy import text

from app.application.ports import AdminActionLogPort, LocationAuditPort
from app.domain.walk.entities import AdminActionEntry, LocationAuditEntry
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, json_dump, to_db


class MariaDbLocationAuditLog(LocationAuditPort):
    """location_audit 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def append(self, entry: LocationAuditEntry) -> None:
        """한 줄 추가(좌표 없음)."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "INSERT INTO location_audit (occurred_at, outing_id, person_id, kind, detail, withdrawn_mark) "
                    "VALUES (:t, :o, :p, :k, :d, :w)"
                ),
                {
                    "t": to_db(entry.occurred_at),
                    "o": entry.outing_id,
                    "p": entry.person_id,
                    "k": entry.kind.value,
                    "d": json_dump(entry.detail),
                    "w": entry.withdrawn_mark,
                },
            )


class MariaDbAdminActionLog(AdminActionLogPort):
    """admin_action_log 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def append(self, entry: AdminActionEntry) -> None:
        """한 줄 추가."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "INSERT INTO admin_action_log (acted_at, operator_id, request_type, target_person_id, "
                    "target_outing_id, base_date, rights_request_id) VALUES (:t, :op, :rt, :p, :o, :b, :r)"
                ),
                {
                    "t": to_db(entry.acted_at),
                    "op": entry.operator_id,
                    "rt": entry.request_type,
                    "p": entry.target_person_id,
                    "o": entry.target_outing_id,
                    "b": entry.base_date,
                    "r": entry.rights_request_id,
                },
            )
