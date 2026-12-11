"""나들이 기록 · 후기 · 사진 · 질문 답 · 좋아요 저장소."""

from datetime import datetime
from typing import Any

from sqlalchemy import text

from app.application.ports import RecordRepositoryPort
from app.domain.entities import MeasuredRecord
from app.domain.record.entities import OutingRecord, Photo, Review, SurveyAnswer
from app.domain.walk.enums import FinishType
from app.infrastructure.mariadb_unit_of_work import (
    MariaDbUnitOfWork,
    from_db_required,
    json_dump,
    json_load,
    to_db,
)

RECORD_COLUMNS = (
    "outing_id, couple_id, pseudonym_id, person_ids, course_id, course_name, outing_date, started_at, ended_at, "
    "walked_minutes, distance_meters, rest_count, finish_type, completed_to_end, location_visible_person_ids"
)


def _record(row: Any) -> OutingRecord:
    """행 → 기록."""
    m = row._mapping
    return OutingRecord(
        outing_id=m["outing_id"],
        couple_id=m["couple_id"],
        pseudonym_id=m["pseudonym_id"],
        person_ids=tuple(json_load(m["person_ids"]) or []),
        course_id=m["course_id"],
        course_name=m["course_name"],
        outing_date=m["outing_date"],
        started_at=from_db_required(m["started_at"]),
        ended_at=from_db_required(m["ended_at"]),
        values=MeasuredRecord(m["walked_minutes"], m["distance_meters"], m["rest_count"]),
        finish_type=FinishType(m["finish_type"]),
        completed_to_end=bool(m["completed_to_end"]),
        location_visible_person_ids=tuple(json_load(m["location_visible_person_ids"]) or []),
    )


def _review(r: Any) -> Review:
    """행 → 후기."""
    return Review(r[0], r[1], r[2], r[3], r[4], r[5], r[6], from_db_required(r[7]), from_db_required(r[8]))


REVIEW_COLUMNS = "review_id, outing_id, writer_id, recipient_id, message, rating, request_id, created_at, updated_at"


class MariaDbRecordRepository(RecordRepositoryPort):
    """기록 묶음 저장소."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def get(self, outing_id: str) -> OutingRecord | None:
        """기록 조회."""
        with self._uow.connection() as conn:
            row = conn.execute(
                text(f"SELECT {RECORD_COLUMNS} FROM outing_record WHERE outing_id = :o"), {"o": outing_id}
            ).first()
        return _record(row) if row else None

    def add(self, record: OutingRecord) -> bool:
        """기록 추가."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    f"INSERT IGNORE INTO outing_record ({RECORD_COLUMNS}) VALUES (:o, :c, :ps, :pids, :course, :cname, "
                    ":d, :s, :e, :wm, :dm, :rc, :ft, :cte, :lv)"
                ),
                {
                    "o": record.outing_id,
                    "c": record.couple_id,
                    "ps": record.pseudonym_id,
                    "pids": json_dump(list(record.person_ids)),
                    "course": record.course_id,
                    "cname": record.course_name,
                    "d": record.outing_date,
                    "s": to_db(record.started_at),
                    "e": to_db(record.ended_at),
                    "wm": record.values.walked_minutes,
                    "dm": record.values.distance_meters,
                    "rc": record.values.rest_count,
                    "ft": record.finish_type.value,
                    "cte": record.completed_to_end,
                    "lv": json_dump(list(record.location_visible_person_ids)),
                },
            )
        return result.rowcount > 0

    def list_by_couple(self, couple_id: str, limit: int) -> list[OutingRecord]:
        """최근 기록부터."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {RECORD_COLUMNS} FROM outing_record WHERE couple_id = :c "
                    "ORDER BY outing_date DESC, ended_at DESC LIMIT :n"
                ),
                {"c": couple_id, "n": limit},
            ).fetchall()
        return [_record(r) for r in rows]

    def find_review(self, outing_id: str, writer_id: str) -> Review | None:
        """내 후기."""
        with self._uow.connection() as conn:
            row = conn.execute(
                text(f"SELECT {REVIEW_COLUMNS} FROM outing_review WHERE outing_id = :o AND writer_id = :w FOR UPDATE"),
                {"o": outing_id, "w": writer_id},
            ).first()
        return _review(row) if row else None

    def upsert_review(self, review: Review) -> None:
        """후기 추가 또는 고침."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    f"INSERT INTO outing_review ({REVIEW_COLUMNS}) VALUES (:id, :o, :w, :r, :m, :rt, :rq, :c, :u) "
                    "ON DUPLICATE KEY UPDATE message = VALUES(message), rating = VALUES(rating), "
                    "request_id = VALUES(request_id), updated_at = VALUES(updated_at)"
                ),
                {
                    "id": review.review_id,
                    "o": review.outing_id,
                    "w": review.writer_id,
                    "r": review.recipient_id,
                    "m": review.message,
                    "rt": review.rating,
                    "rq": review.request_id,
                    "c": to_db(review.created_at),
                    "u": to_db(review.updated_at),
                },
            )

    def reviews(self, outing_id: str) -> list[Review]:
        """나들이 후기."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(f"SELECT {REVIEW_COLUMNS} FROM outing_review WHERE outing_id = :o ORDER BY created_at"),
                {"o": outing_id},
            ).fetchall()
        return [_review(r) for r in rows]

    def photos(self, outing_id: str) -> list[Photo]:
        """사진 키."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT outing_id, photo_id, uploader_id, photo_key, size_bytes, registered_at FROM outing_photo "
                    "WHERE outing_id = :o ORDER BY registered_at"
                ),
                {"o": outing_id},
            ).fetchall()
        return [Photo(r[0], r[1], r[2], r[3], int(r[4]), from_db_required(r[5])) for r in rows]

    def add_photo(self, photo: Photo) -> bool:
        """사진 키 추가."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "INSERT IGNORE INTO outing_photo (outing_id, photo_id, uploader_id, photo_key, size_bytes, "
                    "registered_at) VALUES (:o, :p, :u, :k, :s, :t)"
                ),
                {
                    "o": photo.outing_id,
                    "p": photo.photo_id,
                    "u": photo.uploader_id,
                    "k": photo.photo_key,
                    "s": photo.size_bytes,
                    "t": to_db(photo.registered_at),
                },
            )
        return result.rowcount > 0

    def find_survey(self, outing_id: str, person_id: str) -> SurveyAnswer | None:
        """질문 답."""
        with self._uow.connection() as conn:
            row = conn.execute(
                text(
                    "SELECT outing_id, person_id, skipped, answered_at, walked_together_to_end, held_back, "
                    "held_back_reason, satisfaction FROM survey_answer WHERE outing_id = :o AND person_id = :p"
                ),
                {"o": outing_id, "p": person_id},
            ).first()
        if row is None:
            return None
        return SurveyAnswer(
            row[0],
            row[1],
            bool(row[2]),
            from_db_required(row[3]),
            None if row[4] is None else bool(row[4]),
            None if row[5] is None else bool(row[5]),
            row[6],
            row[7],
        )

    def add_survey(self, answer: SurveyAnswer) -> bool:
        """첫 답만 저장."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "INSERT IGNORE INTO survey_answer (outing_id, person_id, skipped, walked_together_to_end, "
                    "held_back, held_back_reason, satisfaction, answered_at) VALUES (:o, :p, :s, :w, :h, :r, :sat, :t)"
                ),
                {
                    "o": answer.outing_id,
                    "p": answer.person_id,
                    "s": answer.skipped,
                    "w": answer.walked_together_to_end,
                    "h": answer.held_back,
                    "r": answer.held_back_reason,
                    "sat": answer.satisfaction,
                    "t": to_db(answer.answered_at),
                },
            )
        return result.rowcount > 0

    def add_like(self, person_id: str, course_id: str, outing_id: str, liked_at: datetime) -> bool:
        """좋아요 추가."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "INSERT IGNORE INTO course_like (person_id, course_id, outing_id, liked_at) VALUES (:p, :c, :o, :t)"
                ),
                {"p": person_id, "c": course_id, "o": outing_id, "t": to_db(liked_at)},
            )
        return result.rowcount > 0
