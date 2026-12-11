"""나들이 · 참여자 · 멈춤 · 쉼 · 신호 저장소(outing_db, outing_app 계정)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from app.application.ports import OutingRepositoryPort
from app.domain.entities import MeasuredRecord
from app.domain.walk.entities import Outing, Participant, PauseWindow, Rest, RestSignal
from app.domain.walk.enums import DepartureCheck, FinishType, OutingStatus, ParticipantStatus
from app.infrastructure.mariadb_unit_of_work import (
    MariaDbUnitOfWork,
    from_db,
    from_db_required,
    json_dump,
    json_load,
    to_db,
)

OUTING_COLUMNS = (
    "outing_id, couple_id, pseudonym_id, course_id, course_name, bundle_version, start_request_id, status, "
    "pacesetter_person_id, departure_check, weather_warning, config_version, policy, requested_at, started_at, "
    "ended_at, last_correction_at, starter_person_id"
)


def _outing(row: Any) -> Outing:
    """행 → 나들이."""
    m = row._mapping
    return Outing(
        outing_id=m["outing_id"],
        couple_id=m["couple_id"],
        pseudonym_id=m["pseudonym_id"],
        course_id=m["course_id"],
        course_name=m["course_name"],
        bundle_version=int(m["bundle_version"]),
        start_request_id=m["start_request_id"],
        status=OutingStatus(m["status"]),
        pacesetter_person_id=m["pacesetter_person_id"],
        departure_check=DepartureCheck(m["departure_check"]),
        weather_warning=bool(m["weather_warning"]),
        config_version=int(m["config_version"]),
        policy=json_load(m["policy"]) or {},
        requested_at=from_db_required(m["requested_at"]),
        started_at=from_db(m["started_at"]),
        ended_at=from_db(m["ended_at"]),
        last_correction_at=from_db(m["last_correction_at"]),
        starter_person_id=m["starter_person_id"],
    )


def _participant(row: Any) -> Participant:
    """행 → 참여자."""
    m = row._mapping
    return Participant(
        outing_id=m["outing_id"],
        person_id=m["person_id"],
        status=ParticipantStatus(m["status"]),
        device_tokens=list(json_load(m["device_tokens"]) or []),
        child_visibility=dict(json_load(m["child_visibility"]) or {}),
        location_consent_version=m["location_consent_version"],
        permissions_granted=bool(m["permissions_granted"]),
        location_visible_to_partner=bool(m["location_visible_to_partner"]),
        ready_at=from_db(m["ready_at"]),
        last_activity_at=from_db(m["last_activity_at"]),
        collection_stopped_at=from_db(m["collection_stopped_at"]),
        consent_withdrawn_at=from_db(m["consent_withdrawn_at"]),
        finish_request_id=m["finish_request_id"],
        finish_type=FinishType(m["finish_type"]) if m["finish_type"] else None,
        finished_at=from_db(m["finished_at"]),
        measured=MeasuredRecord(m["measured_walked_minutes"], m["measured_distance_meters"], m["measured_rest_count"]),
        location_notice_seen=bool(m["location_notice_seen"]),
        memory_map_consented_at=from_db(m["memory_map_consented_at"]),
    )


def _participant_params(p: Participant) -> dict[str, Any]:
    """참여자 → 묶음 값."""
    return {
        "outing_id": p.outing_id,
        "person_id": p.person_id,
        "status": p.status.value,
        "device_tokens": json_dump(p.device_tokens),
        "child_visibility": json_dump(p.child_visibility),
        "location_consent_version": p.location_consent_version,
        "permissions_granted": p.permissions_granted,
        "location_visible_to_partner": p.location_visible_to_partner,
        "ready_at": to_db(p.ready_at),
        "last_activity_at": to_db(p.last_activity_at),
        "collection_stopped_at": to_db(p.collection_stopped_at),
        "consent_withdrawn_at": to_db(p.consent_withdrawn_at),
        "finish_request_id": p.finish_request_id,
        "finish_type": p.finish_type.value if p.finish_type else None,
        "finished_at": to_db(p.finished_at),
        "measured_walked_minutes": p.measured.walked_minutes,
        "measured_distance_meters": p.measured.distance_meters,
        "measured_rest_count": p.measured.rest_count,
        "location_notice_seen": p.location_notice_seen,
        "memory_map_consented_at": to_db(p.memory_map_consented_at),
    }


class MariaDbOutingRepository(OutingRepositoryPort):
    """나들이 묶음 저장소."""

    def __init__(self, uow: MariaDbUnitOfWork) -> None:
        self._uow = uow

    def _load(self, conn: Connection, where: str, params: dict[str, Any], lock: bool) -> list[Outing]:
        """조건으로 나들이와 참여자를 읽음."""
        suffix = " FOR UPDATE" if lock else ""
        rows = conn.execute(text(f"SELECT {OUTING_COLUMNS} FROM outing WHERE {where}{suffix}"), params).fetchall()
        outings = [_outing(r) for r in rows]
        for outing in outings:
            parts = conn.execute(
                text(f"SELECT * FROM outing_participant WHERE outing_id = :id ORDER BY person_id{suffix}"),
                {"id": outing.outing_id},
            ).fetchall()
            outing.participants = [_participant(r) for r in parts]
        return outings

    def get(self, outing_id: str, for_update: bool = False) -> Outing | None:
        """나들이와 참여자 조회."""
        with self._uow.connection() as conn:
            found = self._load(conn, "outing_id = :id", {"id": outing_id}, for_update)
        return found[0] if found else None

    def find_open_by_couple(self, couple_id: str, for_update: bool = False) -> Outing | None:
        """부부의 진행 중 나들이."""
        with self._uow.connection() as conn:
            found = self._load(conn, "couple_id = :c AND open_flag = 1", {"c": couple_id}, for_update)
        return found[0] if found else None

    def find_by_start_request(self, start_request_id: str) -> Outing | None:
        """시작 요청 번호로 조회."""
        with self._uow.connection() as conn:
            found = self._load(conn, "start_request_id = :r", {"r": start_request_id}, False)
        return found[0] if found else None

    def add(self, outing: Outing) -> None:
        """나들이 · 참여자 추가."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    f"INSERT INTO outing ({OUTING_COLUMNS}) VALUES (:outing_id, :couple_id, :pseudonym_id, :course_id, "
                    ":course_name, :bundle_version, :start_request_id, :status, :pacesetter_person_id, "
                    ":departure_check, "
                    ":weather_warning, :config_version, :policy, :requested_at, :started_at, :ended_at, "
                    ":last_correction_at, :starter_person_id)"
                ),
                self._outing_params(outing),
            )
            for p in outing.participants:
                conn.execute(
                    text(
                        "INSERT INTO outing_participant (outing_id, person_id, status, device_tokens, "
                        "child_visibility, "
                        ""
                        "location_consent_version, permissions_granted, location_visible_to_partner, ready_at, "
                        "last_activity_at, collection_stopped_at, consent_withdrawn_at, finish_request_id, "
                        "finish_type, "
                        ""
                        "finished_at, measured_walked_minutes, measured_distance_meters, measured_rest_count, "
                        "location_notice_seen, memory_map_consented_at) VALUES (:outing_id, :person_id, :status, "
                        ":device_tokens, :child_visibility, :location_consent_version, :permissions_granted, "
                        ":location_visible_to_partner, :ready_at, :last_activity_at, :collection_stopped_at, "
                        ":consent_withdrawn_at, :finish_request_id, :finish_type, :finished_at, "
                        ":measured_walked_minutes, "
                        ""
                        ":measured_distance_meters, :measured_rest_count, :location_notice_seen, "
                        ":memory_map_consented_at)"
                    ),
                    _participant_params(p),
                )

    @staticmethod
    def _outing_params(outing: Outing) -> dict[str, Any]:
        """나들이 → 묶음 값."""
        return {
            "outing_id": outing.outing_id,
            "couple_id": outing.couple_id,
            "pseudonym_id": outing.pseudonym_id,
            "course_id": outing.course_id,
            "course_name": outing.course_name,
            "bundle_version": outing.bundle_version,
            "start_request_id": outing.start_request_id,
            "status": outing.status.value,
            "pacesetter_person_id": outing.pacesetter_person_id,
            "departure_check": outing.departure_check.value,
            "weather_warning": outing.weather_warning,
            "config_version": outing.config_version,
            "policy": json_dump(outing.policy),
            "requested_at": to_db(outing.requested_at),
            "started_at": to_db(outing.started_at),
            "ended_at": to_db(outing.ended_at),
            "last_correction_at": to_db(outing.last_correction_at),
            "starter_person_id": outing.starter_person_id,
        }

    def save(self, outing: Outing) -> None:
        """나들이 · 참여자 상태 저장."""
        with self._uow.connection() as conn:
            conn.execute(
                text(
                    "UPDATE outing SET status = :status, started_at = :started_at, ended_at = :ended_at, "
                    "last_correction_at = :last_correction_at WHERE outing_id = :outing_id"
                ),
                self._outing_params(outing),
            )
            for p in outing.participants:
                conn.execute(
                    text(
                        "UPDATE outing_participant SET status = :status, location_consent_version = "
                        ":location_consent_version, permissions_granted = :permissions_granted, "
                        "location_visible_to_partner = :location_visible_to_partner, ready_at = :ready_at, "
                        "last_activity_at = :last_activity_at, collection_stopped_at = :collection_stopped_at, "
                        "consent_withdrawn_at = :consent_withdrawn_at, finish_request_id = :finish_request_id, "
                        "finish_type = :finish_type, finished_at = :finished_at, "
                        "measured_walked_minutes = :measured_walked_minutes, "
                        "measured_distance_meters = :measured_distance_meters, "
                        "measured_rest_count = :measured_rest_count, location_notice_seen = :location_notice_seen, "
                        "memory_map_consented_at = :memory_map_consented_at "
                        "WHERE outing_id = :outing_id AND person_id = :person_id"
                    ),
                    _participant_params(p),
                )

    def _by_participant(self, where: str, params: dict[str, Any], tail: str = "") -> list[Outing]:
        """참여자 조건으로 나들이 목록."""
        with self._uow.connection() as conn:
            ids = [
                r[0]
                for r in conn.execute(
                    text(
                        "SELECT o.outing_id FROM outing o JOIN outing_participant p ON p.outing_id = o.outing_id "
                        f"WHERE {where} ORDER BY o.requested_at DESC {tail}"
                    ),
                    params,
                ).fetchall()
            ]
            result: list[Outing] = []
            for outing_id in ids:
                result.extend(self._load(conn, "outing_id = :id", {"id": outing_id}, False))
        return result

    def list_invitations(self, person_id: str) -> list[Outing]:
        """그 사람이 INVITED인 참여 대기 나들이."""
        return self._by_participant(
            "p.person_id = :p AND p.status = 'INVITED' AND o.status = 'WAITING_PARTNER'", {"p": person_id}
        )

    def list_participations(self, person_id: str, open_only: bool) -> list[Outing]:
        """그 사람이 참여한 나들이(최근 순)."""
        where = "p.person_id = :p" + (" AND o.open_flag = 1" if open_only else "")
        return self._by_participant(where, {"p": person_id})

    def people_of_couple(self, couple_id: str) -> list[str]:
        """부부 참여자 번호."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT DISTINCT p.person_id FROM outing_participant p JOIN outing o ON o.outing_id = p.outing_id "
                    "WHERE o.couple_id = :c ORDER BY p.person_id"
                ),
                {"c": couple_id},
            ).fetchall()
        return [r[0] for r in rows]

    def list_inactive(self, cutoff: datetime, limit: int) -> list[tuple[str, str]]:
        """WALKING이면서 마지막 활동이 기준 이전."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT outing_id, person_id FROM outing_participant WHERE status = 'WALKING' "
                    "AND last_activity_at <= :cutoff ORDER BY last_activity_at LIMIT :limit"
                ),
                {"cutoff": to_db(cutoff), "limit": limit},
            ).fetchall()
        return [(r[0], r[1]) for r in rows]

    def list_unseen_notices(self, person_id: str) -> list[Outing]:
        """위치 보임이 켜졌던 닫힌 나들이 중 통보 미표시."""
        return self._by_participant(
            "p.person_id = :p AND p.location_visible_to_partner = TRUE AND p.location_notice_seen = FALSE "
            "AND o.status IN ('ENDED', 'STOPPED')",
            {"p": person_id},
        )

    def list_closed_since(self, since: datetime, limit: int) -> list[Outing]:
        """기준 뒤 닫힌 나들이."""
        with self._uow.connection() as conn:
            return self._load(
                conn,
                "status IN ('ENDED', 'STOPPED') AND ended_at >= :since ORDER BY ended_at LIMIT :limit",
                {"since": to_db(since), "limit": limit},
                False,
            )

    def pauses(self, outing_id: str, person_id: str) -> list[PauseWindow]:
        """멈춤 구간."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT paused_at, resumed_at FROM participant_pause_window WHERE outing_id = :o "
                    "AND person_id = :p ORDER BY paused_at"
                ),
                {"o": outing_id, "p": person_id},
            ).fetchall()
        return [PauseWindow(from_db_required(r[0]), from_db(r[1])) for r in rows]

    def open_pause(self, outing_id: str, person_id: str, paused_at: datetime) -> bool:
        """멈춤 시작(멈춤 중이면 False)."""
        with self._uow.connection() as conn:
            open_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM participant_pause_window WHERE outing_id = :o AND person_id = :p "
                    "AND resumed_at IS NULL FOR UPDATE"
                ),
                {"o": outing_id, "p": person_id},
            ).scalar_one()
            if open_count:
                return False
            conn.execute(
                text(
                    "INSERT IGNORE INTO participant_pause_window (outing_id, person_id, paused_at) VALUES (:o, :p, :t)"
                ),
                {"o": outing_id, "p": person_id, "t": to_db(paused_at)},
            )
        return True

    def close_pause(self, outing_id: str, person_id: str, resumed_at: datetime) -> bool:
        """멈춤 끝(멈춤 중이 아니면 False)."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "UPDATE participant_pause_window SET resumed_at = :t WHERE outing_id = :o AND person_id = :p "
                    "AND resumed_at IS NULL"
                ),
                {"o": outing_id, "p": person_id, "t": to_db(resumed_at)},
            )
        return result.rowcount > 0

    def add_rest(self, rest: Rest) -> bool:
        """쉼 추가(같은 번호면 False)."""
        with self._uow.connection() as conn:
            result = conn.execute(
                text(
                    "INSERT IGNORE INTO outing_rest (rest_id, outing_id, person_id, rest_stop_id, started_at) "
                    "VALUES (:r, :o, :p, :s, :t)"
                ),
                {
                    "r": rest.rest_id,
                    "o": rest.outing_id,
                    "p": rest.person_id,
                    "s": rest.rest_stop_id,
                    "t": to_db(rest.started_at),
                },
            )
        return result.rowcount > 0

    def rests_of(self, outing_id: str, person_id: str) -> list[Rest]:
        """그 사람 쉼."""
        with self._uow.connection() as conn:
            rows = conn.execute(
                text(
                    "SELECT rest_id, outing_id, person_id, rest_stop_id, started_at FROM outing_rest "
                    "WHERE outing_id = :o AND person_id = :p ORDER BY started_at"
                ),
                {"o": outing_id, "p": person_id},
            ).fetchall()
        return [Rest(r[0], r[1], r[2], r[3], from_db_required(r[4])) for r in rows]

    def find_signal(self, signal_id: str) -> RestSignal | None:
        """신호 조회."""
        with self._uow.connection() as conn:
            row = conn.execute(
                text("SELECT signal_id, outing_id, pressed_at, recorded_at FROM rest_signal WHERE signal_id = :s"),
                {"s": signal_id},
            ).first()
        return RestSignal(row[0], row[1], from_db_required(row[2]), from_db_required(row[3])) if row else None

    def last_signal(self, outing_id: str) -> RestSignal | None:
        """나들이의 마지막 신호."""
        with self._uow.connection() as conn:
            row = conn.execute(
                text(
                    "SELECT signal_id, outing_id, pressed_at, recorded_at FROM rest_signal WHERE outing_id = :o "
                    "ORDER BY pressed_at DESC LIMIT 1"
                ),
                {"o": outing_id},
            ).first()
        return RestSignal(row[0], row[1], from_db_required(row[2]), from_db_required(row[3])) if row else None

    def add_signal(self, signal: RestSignal) -> None:
        """신호 추가(동시 같은 번호는 무시)."""
        with self._uow.connection() as conn:
            try:
                conn.execute(
                    text(
                        "INSERT INTO rest_signal (signal_id, outing_id, pressed_at, recorded_at) VALUES (:s, :o, :p, "
                        ":r)"
                    ),
                    {
                        "s": signal.signal_id,
                        "o": signal.outing_id,
                        "p": to_db(signal.pressed_at),
                        "r": to_db(signal.recorded_at),
                    },
                )
            except IntegrityError:
                return
