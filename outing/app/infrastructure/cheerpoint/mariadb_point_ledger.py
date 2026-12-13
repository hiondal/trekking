"""포인트 통장 원장 · 요약 표(포인트는 돈이 아님)."""

from datetime import datetime

from sqlalchemy import text

from app.application.ports import PointLedgerPort
from app.domain.cheerpoint.entities import PointEntry
from app.domain.cheerpoint.enums import PointReason
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, from_db_required, to_db


class MariaDbPointLedger(PointLedgerPort):
    """point_entry · point_summary 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def lock_summary(self, couple_id: str, now: datetime) -> int:
        """요약 표 행을 만들거나 잠금."""
        with self._uow.connection() as conn:
            conn.execute(
                text("INSERT IGNORE INTO point_summary (couple_id, total_points, updated_at) VALUES (:c, 0, :t)"),
                {"c": couple_id, "t": to_db(now)},
            )
            return int(
                conn.execute(
                    text("SELECT total_points FROM point_summary WHERE couple_id = :c FOR UPDATE"), {"c": couple_id}
                ).scalar_one()
            )

    def earned_in_outing(self, outing_id: str) -> int:
        """나들이 적립 합계."""
        with self._uow.connection() as conn:
            return int(
                conn.execute(
                    text("SELECT COALESCE(SUM(points), 0) FROM point_entry WHERE outing_id = :o"), {"o": outing_id}
                ).scalar_one()
            )

    def add_entry(self, entry: PointEntry) -> bool:
        """원장 추가 + 요약 표 합계 갱신."""
        with self._uow.connection() as conn:
            inserted = conn.execute(
                text(
                    "INSERT IGNORE INTO point_entry (entry_id, couple_id, outing_id, reason, unique_key, points, "
                    "capped, "
                    "earned_at) VALUES (:id, :c, :o, :r, :k, :p, :cap, :t)"
                ),
                {
                    "id": entry.entry_id,
                    "c": entry.couple_id,
                    "o": entry.outing_id,
                    "r": entry.reason.value,
                    "k": entry.unique_key,
                    "p": entry.points,
                    "cap": entry.capped,
                    "t": to_db(entry.earned_at),
                },
            ).rowcount
            if inserted:
                conn.execute(
                    text(
                        "UPDATE point_summary SET total_points = total_points + :p, updated_at = :t WHERE couple_id = "
                        ":c"
                    ),
                    {"p": entry.points, "t": to_db(entry.earned_at), "c": entry.couple_id},
                )
        return inserted > 0

    def total(self, couple_id: str) -> int:
        """누적 포인트."""
        with self._uow.connection() as conn:
            value = conn.execute(
                text("SELECT total_points FROM point_summary WHERE couple_id = :c"), {"c": couple_id}
            ).scalar()
        return int(value or 0)

    def history(self, couple_id: str, offset: int, limit: int, *, outing_id: str | None = None) -> list[PointEntry]:
        """부부의 최근 이력. 나들이 번호가 있으면 쪽을 나누기 전에 해당 행만 걸러 냄."""
        where = "couple_id = :c"
        params: dict[str, int | str] = {"c": couple_id, "n": limit, "off": offset}
        if outing_id is not None:
            where += " AND outing_id = :o"
            params["o"] = outing_id
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT entry_id, couple_id, outing_id, reason, unique_key, points, capped, earned_at "
                    f"FROM point_entry WHERE {where} ORDER BY earned_at DESC, entry_id LIMIT :n OFFSET :off"
                ),
                params,
            ).fetchall()
        return [
            PointEntry(r[0], r[1], r[2], PointReason(r[3]), r[4], int(r[5]), bool(r[6]), from_db_required(r[7]))
            for r in rows
        ]
