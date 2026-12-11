"""코스 모델 저장소(MariaDB). course · course_segment · course_checkpoint · shelter · course_license ·
control_source · manual_control_check 표를 맡음."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError

from app.application.models.common import CourseError
from app.application.models.records import ShelterLocator
from app.application.ports import CourseRepositoryPort
from app.domain.entities import (
    AccessPath,
    Checkpoint,
    ControlSource,
    Course,
    CourseSegment,
    GeoPoint,
    LicenseInfo,
    Shelter,
)
from app.domain.enums import (
    CheckMethod,
    ControlSourceType,
    ControlStatus,
    Season,
    ShelterAvailability,
    ShelterCheckStatus,
    ShelterType,
    SlopeLevel,
    VerificationStatus,
)
from app.domain.polyline import decode_polyline, encode_polyline
from app.infrastructure.database import SqlRepository, from_db, json_dump, json_load, to_db

COURSE_COLUMNS = (
    "course_id, course_name, distinguishing_name, region_code, route_polyline, start_lat, start_lng, distance_km, "
    "distance_verification, ascent_level, stair_level, photo_keys, control_status, control_status_checked_at, "
    "control_status_changed_at, like_count, bundle_version, checked_by, checked_date, measured_season"
)


def _f(value: Decimal | float | None) -> float | None:
    return float(value) if value is not None else None


def _in_clause(prefix: str, values: list[str]) -> tuple[str, dict[str, Any]]:
    """IN 절 자리표시자와 값을 만듦(값은 묶음 인자로만 전달, SQL 문자열에 넣지 않음)."""
    names = [f"{prefix}{i}" for i in range(len(values))]
    return ", ".join(f":{n}" for n in names), dict(zip(names, values, strict=True))


class MariaDbCourseRepository(SqlRepository, CourseRepositoryPort):
    """CourseRepositoryPort 구현. 코스 하나를 7개 표에서 모아 도메인 모양으로 만듦."""

    def _load(self, where: str, params: dict[str, Any]) -> list[Course]:
        rows = self._rows(f"SELECT {COURSE_COLUMNS} FROM course WHERE {where} ORDER BY course_name", params)
        if not rows:
            return []
        placeholders, ids = _in_clause("c", [r["course_id"] for r in rows])
        segs = self._rows(
            f"SELECT * FROM course_segment WHERE course_id IN ({placeholders}) ORDER BY segment_order", ids
        )
        cps = self._rows(
            f"SELECT * FROM course_checkpoint WHERE course_id IN ({placeholders}) "
            "ORDER BY segment_order, checkpoint_order",
            ids,
        )
        shelters = self._rows(f"SELECT * FROM shelter WHERE course_id IN ({placeholders}) ORDER BY shelter_order", ids)
        lics = self._rows(
            f"SELECT * FROM course_license WHERE course_id IN ({placeholders}) ORDER BY license_order", ids
        )
        srcs = self._rows(f"SELECT * FROM control_source WHERE course_id IN ({placeholders}) ORDER BY source_type", ids)
        cp_by: dict[tuple[str, int], list[Checkpoint]] = defaultdict(list)
        for c in cps:
            cp_by[(c["course_id"], c["segment_order"])].append(
                Checkpoint(c["name"], c["cumulative_standard_minutes"], GeoPoint(float(c["lat"]), float(c["lng"])))
            )
        seg_by: dict[str, list[CourseSegment]] = defaultdict(list)
        for s in segs:
            seg_by[s["course_id"]].append(
                CourseSegment(
                    order=s["segment_order"],
                    from_point_ref=s["from_point_ref"],
                    to_point_ref=s["to_point_ref"],
                    standard_minutes=s["standard_minutes"],
                    measured_by=s["measured_by"],
                    measured_date=s["measured_date"],
                    checkpoints=cp_by.get((s["course_id"], s["segment_order"]), []),
                )
            )
        sh_by: dict[str, list[Shelter]] = defaultdict(list)
        for s in shelters:
            sh_by[s["course_id"]].append(self._to_shelter(s))
        lic_by: dict[str, list[LicenseInfo]] = defaultdict(list)
        for x in lics:
            lic_by[x["course_id"]].append(
                LicenseInfo(x["kogl_type"], x["agency_name"], x["dataset_name"], bool(x["is_modified"]))
            )
        src_by: dict[str, list[ControlSource]] = defaultdict(list)
        for x in srcs:
            src_by[x["course_id"]].append(
                ControlSource(
                    source_type=ControlSourceType(x["source_type"]),
                    agency_name=x["agency_name"],
                    source_ref=x["source_ref"],
                    official_site_url=x["official_site_url"],
                    check_method=CheckMethod(x["check_method"]),
                    is_controlled=None if x["is_controlled"] is None else bool(x["is_controlled"]),
                    last_success_at=from_db(x["last_success_at"]),
                )
            )
        return [
            Course(
                course_id=r["course_id"],
                course_name=r["course_name"],
                distinguishing_name=r["distinguishing_name"],
                region_code=r["region_code"],
                route_points=decode_polyline(r["route_polyline"]),
                start=GeoPoint(float(r["start_lat"]), float(r["start_lng"])),
                distance_km=_f(r["distance_km"]),
                distance_verification=VerificationStatus(r["distance_verification"]),
                ascent_level=SlopeLevel(r["ascent_level"]),
                stair_level=SlopeLevel(r["stair_level"]),
                photo_keys=list(json_load(r["photo_keys"]) or []),
                control_status=ControlStatus(r["control_status"]),
                control_status_checked_at=from_db(r["control_status_checked_at"]),
                control_status_changed_at=from_db(r["control_status_changed_at"]),
                like_count=r["like_count"],
                bundle_version=r["bundle_version"],
                checked_by=r["checked_by"],
                checked_date=r["checked_date"],
                measured_season=Season(r["measured_season"]),
                segments=seg_by.get(r["course_id"], []),
                shelters=sh_by.get(r["course_id"], []),
                licenses=lic_by.get(r["course_id"], []),
                control_sources=src_by.get(r["course_id"], []),
            )
            for r in rows
        ]

    @staticmethod
    def _to_shelter(s: dict[str, Any]) -> Shelter:
        access = (
            AccessPath(
                walk_minutes=s["access_walk_minutes"],
                distance_m=s["access_distance_m"],
                description=s["access_description"],
                measured_by=s["access_measured_by"],
                measured_date=s["access_measured_date"],
            )
            if s["access_walk_minutes"] is not None
            else None
        )
        return Shelter(
            shelter_id=s["shelter_id"],
            course_id=s["course_id"],
            client_ref=s["client_ref"],
            shelter_type=ShelterType(s["shelter_type"]),
            name=s["name"],
            order=s["shelter_order"],
            location=GeoPoint(float(s["lat"]), float(s["lng"])),
            is_off_course=bool(s["is_off_course"]),
            access_path=access,
            availability=ShelterAvailability(s["availability"]),
            check_status=ShelterCheckStatus(s["check_status"]),
            last_checked_date=s["last_checked_date"],
            photo_keys=list(json_load(s["photo_keys"]) or []),
            checked_by=s["checked_by"],
        )

    def get(self, course_id: str) -> Course | None:
        """코스 한 개."""
        found = self._load("course_id = :id", {"id": course_id})
        return found[0] if found else None

    def list_by_region(self, region_code: str) -> list[Course]:
        """지역 코스 목록."""
        return self._load("region_code = :r AND status = 'REGISTERED'", {"r": region_code})

    def list_all(self) -> list[Course]:
        """전체 코스."""
        return self._load("status = 'REGISTERED'", {})

    def get_many(self, course_ids: list[str]) -> dict[str, Course]:
        """여러 코스."""
        if not course_ids:
            return {}
        placeholders, params = _in_clause("q", list(dict.fromkeys(course_ids)))
        return {c.course_id: c for c in self._load(f"course_id IN ({placeholders})", params)}

    def name_exists(self, course_name: str) -> bool:
        """같은 이름 코스 존재 여부."""
        return self._row("SELECT 1 AS x FROM course WHERE course_name = :n LIMIT 1", {"n": course_name}) is not None

    def add(self, course: Course) -> None:
        """코스와 하위 행 저장. 이름 · 구별 이름 중복이면 409."""
        try:
            self._insert(course)
        except IntegrityError as exc:
            if "uk_course_name_distinct" in str(exc.orig):
                raise CourseError("DUPLICATE_COURSE", "같은 이름 · 구별 이름의 코스가 이미 있어요", 409) from exc
            raise

    def _insert(self, course: Course) -> None:
        self._exec(
            "INSERT INTO course (course_id, course_name, distinguishing_name, region_code, status, route_polyline, "
            "start_lat, start_lng, distance_km, distance_verification, ascent_level, stair_level, photo_keys, "
            "control_status, like_count, bundle_version, checked_by, checked_date, measured_season) VALUES "
            "(:id, :name, :dname, :region, 'REGISTERED', :poly, :lat, :lng, :dist, :dver, :asc, :stair, :photos, "
            ":cstatus, 0, 0, :by, :cdate, :season)",
            {
                "id": course.course_id,
                "name": course.course_name,
                "dname": course.distinguishing_name,
                "region": course.region_code,
                "poly": encode_polyline(course.route_points),
                "lat": round(course.start.lat, 6),
                "lng": round(course.start.lng, 6),
                "dist": course.distance_km,
                "dver": course.distance_verification.value,
                "asc": course.ascent_level.value,
                "stair": course.stair_level.value,
                "photos": json_dump(course.photo_keys),
                "cstatus": course.control_status.value,
                "by": course.checked_by,
                "cdate": course.checked_date,
                "season": course.measured_season.value,
            },
        )
        for seg in course.segments:
            self._exec(
                "INSERT INTO course_segment (course_id, segment_order, from_point_ref, to_point_ref, standard_minutes, "
                "measured_by, measured_date) VALUES (:id, :o, :f, :t, :m, :by, :d)",
                {
                    "id": course.course_id,
                    "o": seg.order,
                    "f": seg.from_point_ref,
                    "t": seg.to_point_ref,
                    "m": seg.standard_minutes,
                    "by": seg.measured_by,
                    "d": seg.measured_date,
                },
            )
            for i, cp in enumerate(seg.checkpoints, start=1):
                self._exec(
                    "INSERT INTO course_checkpoint (course_id, segment_order, checkpoint_order, name, "
                    "cumulative_standard_minutes, lat, lng) VALUES (:id, :o, :i, :n, :m, :lat, :lng)",
                    {
                        "id": course.course_id,
                        "o": seg.order,
                        "i": i,
                        "n": cp.name,
                        "m": cp.cumulative_standard_minutes,
                        "lat": round(cp.location.lat, 6),
                        "lng": round(cp.location.lng, 6),
                    },
                )
        for sh in course.shelters:
            ap = sh.access_path
            self._exec(
                "INSERT INTO shelter (shelter_id, course_id, client_ref, shelter_type, name, shelter_order, lat, lng, "
                "is_off_course, access_walk_minutes, access_distance_m, access_description, access_measured_by, "
                "access_measured_date, availability, check_status, last_checked_date, photo_keys, checked_by) VALUES "
                "(:sid, :id, :ref, :type, :name, :o, :lat, :lng, :off, :aw, :ad, :adesc, :aby, :adate, :avail, "
                ":cs, :lcd, :photos, :by)",
                {
                    "sid": sh.shelter_id,
                    "id": course.course_id,
                    "ref": sh.client_ref,
                    "type": sh.shelter_type.value,
                    "name": sh.name,
                    "o": sh.order,
                    "lat": round(sh.location.lat, 6),
                    "lng": round(sh.location.lng, 6),
                    "off": int(sh.is_off_course),
                    "aw": ap.walk_minutes if ap else None,
                    "ad": ap.distance_m if ap else None,
                    "adesc": ap.description if ap else None,
                    "aby": ap.measured_by if ap else None,
                    "adate": ap.measured_date if ap else None,
                    "avail": sh.availability.value,
                    "cs": sh.check_status.value,
                    "lcd": sh.last_checked_date,
                    "photos": json_dump(sh.photo_keys),
                    "by": sh.checked_by,
                },
            )
        for i, lic in enumerate(course.licenses, start=1):
            self._exec(
                "INSERT INTO course_license (course_id, license_order, kogl_type, agency_name, dataset_name, "
                "is_modified) VALUES (:id, :i, :k, :a, :d, :m)",
                {
                    "id": course.course_id,
                    "i": i,
                    "k": lic.kogl_type,
                    "a": lic.agency_name,
                    "d": lic.dataset_name,
                    "m": int(lic.is_modified),
                },
            )
        for src in course.control_sources:
            self._exec(
                "INSERT INTO control_source (course_id, source_type, agency_name, source_ref, official_site_url, "
                "check_method, is_controlled, last_success_at) VALUES (:id, :t, :a, :r, :u, :m, :c, :ls)",
                {
                    "id": course.course_id,
                    "t": src.source_type.value,
                    "a": src.agency_name,
                    "r": src.source_ref,
                    "u": src.official_site_url,
                    "m": src.check_method.value,
                    "c": None if src.is_controlled is None else int(src.is_controlled),
                    "ls": to_db(src.last_success_at),
                },
            )

    def update_control_source(self, course_id: str, source: ControlSource) -> None:
        """출처 값 갱신."""
        self._exec(
            "UPDATE control_source SET is_controlled = :c, last_success_at = :ls "
            "WHERE course_id = :id AND source_type = :t",
            {
                "c": None if source.is_controlled is None else int(source.is_controlled),
                "ls": to_db(source.last_success_at),
                "id": course_id,
                "t": source.source_type.value,
            },
        )

    def update_control_status(
        self, course_id: str, status: ControlStatus, checked_at: datetime, changed_at: datetime | None
    ) -> None:
        """코스 통제 상태 저장."""
        self._exec(
            "UPDATE course SET control_status = :s, control_status_checked_at = :ca, "
            "control_status_changed_at = COALESCE(:cg, control_status_changed_at) WHERE course_id = :id",
            {"s": status.value, "ca": to_db(checked_at), "cg": to_db(changed_at), "id": course_id},
        )

    def add_manual_check(
        self,
        course_id: str,
        source_type: ControlSourceType,
        is_controlled: bool,
        checked_at: datetime,
        notice_url: str,
        operator_id: str,
    ) -> None:
        """수기 확인 기록 덧붙임."""
        self._exec(
            "INSERT INTO manual_control_check (course_id, source_type, is_controlled, checked_at, official_notice_url, "
            "operator_id) VALUES (:id, :t, :c, :at, :u, :op)",
            {
                "id": course_id,
                "t": source_type.value,
                "c": int(is_controlled),
                "at": to_db(checked_at),
                "u": notice_url,
                "op": operator_id,
            },
        )

    def increment_like(self, course_id: str) -> bool:
        """좋아요 +1."""
        return bool(
            self._exec(
                "UPDATE course SET like_count = like_count + 1 WHERE course_id = :id", {"id": course_id}
            ).rowcount
        )

    def set_bundle_version(self, course_id: str, version: int) -> None:
        """묶음 판 번호 저장."""
        self._exec("UPDATE course SET bundle_version = :v WHERE course_id = :id", {"v": version, "id": course_id})

    _LOCATOR_SQL = (
        "SELECT s.shelter_id, s.course_id, c.course_name, s.name AS shelter_name, s.shelter_type, s.last_checked_date, "
        "s.check_status FROM shelter s JOIN course c ON c.course_id = s.course_id"
    )

    @staticmethod
    def _to_locator(r: dict[str, Any]) -> ShelterLocator:
        return ShelterLocator(
            shelter_id=r["shelter_id"],
            course_id=r["course_id"],
            course_name=r["course_name"],
            shelter_name=r["shelter_name"],
            shelter_type=ShelterType(r["shelter_type"]),
            last_checked_date=r["last_checked_date"],
            check_status=ShelterCheckStatus(r["check_status"]),
        )

    def find_shelter(self, shelter_id: str) -> ShelterLocator | None:
        """쉼터 찾기."""
        row = self._row(f"{self._LOCATOR_SQL} WHERE s.shelter_id = :id", {"id": shelter_id})
        return self._to_locator(row) if row else None

    def list_shelters(self) -> list[ShelterLocator]:
        """모든 쉼터 요약."""
        return [self._to_locator(r) for r in self._rows(f"{self._LOCATOR_SQL} ORDER BY c.course_name, s.shelter_order")]

    def update_shelter_check(
        self,
        shelter_id: str,
        checked_date: date,
        availability: ShelterAvailability,
        photo_keys: list[str],
        checked_by: str,
    ) -> None:
        """쉼터 재확인 저장."""
        self._exec(
            "UPDATE shelter SET check_status = 'RECHECKED', last_checked_date = :d, availability = :a, "
            "photo_keys = :p, checked_by = :by WHERE shelter_id = :id",
            {
                "d": checked_date,
                "a": availability.value,
                "p": json_dump(photo_keys),
                "by": checked_by[:50],
                "id": shelter_id,
            },
        )

    def set_shelter_check_status(self, shelter_ids: list[str], status: ShelterCheckStatus) -> int:
        """확인 상태 일괄 변경."""
        if not shelter_ids:
            return 0
        placeholders, params = _in_clause("s", shelter_ids)
        params["st"] = status.value
        return int(
            self._exec(f"UPDATE shelter SET check_status = :st WHERE shelter_id IN ({placeholders})", params).rowcount
        )
