"""DB 예약 표(SKIP LOCKED로 여러 작업자가 나눠 가져감)."""

from datetime import datetime

from sqlalchemy import bindparam, text

from app.application.ports import SchedulePort
from app.domain.walk.entities import ScheduleJob
from app.domain.walk.enums import ScheduleKind, ScheduleStatus
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, from_db_required, json_dump, json_load, to_db


class MariaDbScheduleTable(SchedulePort):
    """schedule_job 표."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def add(self, job: ScheduleJob) -> None:
        """예약 추가."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "INSERT INTO schedule_job (job_id, kind, outing_id, person_id, ref_id, due_at, status, payload) "
                    "VALUES (:j, :k, :o, :p, :r, :d, :s, :pl)"
                ),
                {
                    "j": job.job_id,
                    "k": job.kind.value,
                    "o": job.outing_id,
                    "p": job.person_id,
                    "r": job.ref_id,
                    "d": to_db(job.due_at),
                    "s": job.status.value,
                    "pl": json_dump(job.payload),
                },
            )

    def fetch_due(self, kind: ScheduleKind, now: datetime, limit: int) -> list[ScheduleJob]:
        """만기 예약을 잠가 가져옴."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT job_id, kind, outing_id, person_id, ref_id, due_at, status, payload FROM schedule_job "
                    "WHERE status = 'PENDING' AND kind = :k AND due_at <= :now ORDER BY due_at LIMIT :limit "
                    "FOR UPDATE SKIP LOCKED"
                ),
                {"k": kind.value, "now": to_db(now), "limit": limit},
            ).fetchall()
        return [
            ScheduleJob(
                r[0],
                ScheduleKind(r[1]),
                r[2],
                from_db_required(r[5]),
                r[3],
                r[4],
                ScheduleStatus(r[6]),
                dict(json_load(r[7]) or {}),
            )
            for r in rows
        ]

    def mark_done(self, job_id: str) -> None:
        """처리됨."""
        with self._uow.connection() as conn:
            conn.execute(text("UPDATE schedule_job SET status = 'DONE' WHERE job_id = :j"), {"j": job_id})

    def cancel(
        self, outing_id: str, kind: ScheduleKind, person_id: str | None = None, ref_id: str | None = None
    ) -> int:
        """조건 맞는 대기 예약 취소."""
        sql = "UPDATE schedule_job SET status = 'CANCELLED' WHERE outing_id = :o AND kind = :k AND status = 'PENDING'"
        params: dict[str, object] = {"o": outing_id, "k": kind.value}
        if person_id is not None:
            sql += " AND person_id = :p"
            params["p"] = person_id
        if ref_id is not None:
            sql += " AND ref_id = :r"
            params["r"] = ref_id
        with self._uow.connection() as conn:
            return conn.execute(text(sql), params).rowcount

    def cancel_all(self, outing_id: str, kinds: list[ScheduleKind]) -> int:
        """나들이의 대기 예약 일괄 취소."""
        stmt = text(
            "UPDATE schedule_job SET status = 'CANCELLED' WHERE outing_id = :o AND status = 'PENDING' AND kind "
            "IN :kinds"
        ).bindparams(bindparam("kinds", expanding=True))
        with self._uow.connection() as conn:
            return conn.execute(stmt, {"o": outing_id, "kinds": [k.value for k in kinds]}).rowcount
