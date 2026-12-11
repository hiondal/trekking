"""쉬어가자 알림 저장소."""

from datetime import datetime

from sqlalchemy import text

from app.application.ports import AlertRepositoryPort
from app.domain.walk.entities import RestAlert
from app.domain.walk.enums import AlertStatus, AlertTarget
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, from_db, from_db_required, to_db


class MariaDbAlertRepository(AlertRepositoryPort):
    """rest_alert 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def get(self, alert_id: str, for_update: bool = False) -> RestAlert | None:
        """알림 조회."""
        suffix = " FOR UPDATE" if for_update else ""
        with self._uow.connection() as conn:
            row = conn.execute(
                text(
                    "SELECT alert_id, outing_id, rest_stop_id, target, status, decided_at, acknowledged_at, resent_at "
                    f"FROM rest_alert WHERE alert_id = :a{suffix}"
                ),
                {"a": alert_id},
            ).first()
        if row is None:
            return None
        return RestAlert(
            row[0],
            row[1],
            row[2],
            AlertTarget(row[3]),
            AlertStatus(row[4]),
            from_db_required(row[5]),
            from_db(row[6]),
            from_db(row[7]),
        )

    def add(self, alert: RestAlert) -> bool:
        """알림 추가(같은 번호면 False)."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "INSERT IGNORE INTO rest_alert (alert_id, outing_id, rest_stop_id, target, status, decided_at) "
                    "VALUES (:a, :o, :r, :t, :s, :d)"
                ),
                {
                    "a": alert.alert_id,
                    "o": alert.outing_id,
                    "r": alert.rest_stop_id,
                    "t": alert.target.value,
                    "s": alert.status.value,
                    "d": to_db(alert.decided_at),
                },
            )
        return result.rowcount > 0

    def update_status(self, alert_id: str, status: AlertStatus, at: datetime) -> None:
        """상태 변경."""
        column = "resent_at" if status == AlertStatus.RESENT else "acknowledged_at"
        with self._uow.connection() as conn:
            conn.execute(
                text(f"UPDATE rest_alert SET status = :s, {column} = :t WHERE alert_id = :a"),
                {"s": status.value, "t": to_db(at), "a": alert_id},
            )
