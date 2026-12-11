"""자녀 응원 저장소(돈 · 선물 칸 없음)."""

from datetime import datetime
from typing import Any

from sqlalchemy import text

from app.application.ports import CheerRepositoryPort
from app.domain.cheerpoint.entities import Cheer
from app.domain.cheerpoint.enums import CheerStatus
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, from_db, to_db

CHEER_COLUMNS = (
    "cheer_id, request_id, couple_id, child_id, sender_title, recipient_parent_id, preset_phrase_id, message, status, "
    "opened_outing_id, opened_rest_id, opened_at, points"
)


def _cheer(r: Any) -> Cheer:
    """행 → 응원."""
    return Cheer(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], CheerStatus(r[8]), r[9], r[10], from_db(r[11]), r[12])


class MariaDbCheerRepository(CheerRepositoryPort):
    """cheer 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def _one(self, where: str, params: dict[str, Any], tail: str = "") -> Cheer | None:
        """조건 1건."""
        with self._uow.connection() as conn:
            row = conn.execute(text(f"SELECT {CHEER_COLUMNS} FROM cheer WHERE {where} {tail}"), params).first()
        return _cheer(row) if row else None

    def find_by_request(self, request_id: str) -> Cheer | None:
        """요청 번호로 조회."""
        return self._one("request_id = :r", {"r": request_id})

    def count_pending(self, couple_id: str, recipient_parent_id: str) -> int:
        """대기 응원 수(행 잠금으로 동시 한도 초과 막음)."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT cheer_id FROM cheer WHERE couple_id = :c AND recipient_parent_id = :p "
                    "AND status = 'PENDING' FOR UPDATE"
                ),
                {"c": couple_id, "p": recipient_parent_id},
            ).fetchall()
        return len(rows)

    def add(self, cheer: Cheer) -> None:
        """응원 추가."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "INSERT INTO cheer (cheer_id, request_id, couple_id, child_id, sender_title, recipient_parent_id, "
                    "preset_phrase_id, message, status) VALUES (:id, :r, :c, :ch, :t, :p, :ph, :m, :s)"
                ),
                {
                    "id": cheer.cheer_id,
                    "r": cheer.request_id,
                    "c": cheer.couple_id,
                    "ch": cheer.child_id,
                    "t": cheer.sender_title,
                    "p": cheer.recipient_parent_id,
                    "ph": cheer.preset_phrase_id,
                    "m": cheer.message,
                    "s": cheer.status.value,
                },
            )

    def pending_for(self, couple_id: str, recipient_parent_id: str, for_update: bool) -> list[Cheer]:
        """대기 응원(오래된 순)."""
        suffix = " FOR UPDATE" if for_update else ""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {CHEER_COLUMNS} FROM cheer WHERE couple_id = :c AND recipient_parent_id = :p "
                    f"AND status = 'PENDING' ORDER BY cheer_id{suffix}"
                ),
                {"c": couple_id, "p": recipient_parent_id},
            ).fetchall()
        return [_cheer(r) for r in rows]

    def last_opened_at(self, outing_id: str, recipient_parent_id: str) -> datetime | None:
        """그 나들이에서 마지막 열린 시각."""
        with self._uow.connection() as conn:
            value = conn.execute(
                text("SELECT MAX(opened_at) FROM cheer WHERE opened_outing_id = :o AND recipient_parent_id = :p"),
                {"o": outing_id, "p": recipient_parent_id},
            ).scalar()
        return from_db(value)

    def mark_opened(self, cheer_id: str, outing_id: str, rest_id: str, opened_at: datetime, points: int) -> None:
        """열림 표시."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "UPDATE cheer SET status = 'OPENED', opened_outing_id = :o, opened_rest_id = :r, opened_at = :t, "
                    "points = :pt WHERE cheer_id = :id AND status = 'PENDING'"
                ),
                {"o": outing_id, "r": rest_id, "t": to_db(opened_at), "pt": points, "id": cheer_id},
            )

    def opened_for_rest(self, rest_id: str, recipient_parent_id: str) -> Cheer | None:
        """쉼에서 열린 응원."""
        return self._one(
            "opened_rest_id = :r AND recipient_parent_id = :p",
            {"r": rest_id, "p": recipient_parent_id},
            "ORDER BY opened_at LIMIT 1",
        )

    def opened_in_outing(self, outing_id: str) -> list[Cheer]:
        """나들이에서 열린 응원."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(f"SELECT {CHEER_COLUMNS} FROM cheer WHERE opened_outing_id = :o ORDER BY opened_at"),
                {"o": outing_id},
            ).fetchall()
        return [_cheer(r) for r in rows]
