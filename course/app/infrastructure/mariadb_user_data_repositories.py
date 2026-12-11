"""부부 데이터 · 제보 저장소(saved_course · pass_interest · shelter_report_group · daily_shelter_check 표)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.exc import IntegrityError

from app.application.models.records import DailyCheckResult
from app.application.ports import InterestRepositoryPort, SavedCourseRepositoryPort, ShelterReportRepositoryPort
from app.domain.entities import ReportGroup, SavedCourse
from app.domain.enums import ReportType
from app.infrastructure.database import SqlRepository, from_db, from_db_required, json_dump, json_load, to_db


class MariaDbSavedCourseRepository(SqlRepository, SavedCourseRepositoryPort):
    """SavedCourseRepositoryPort 구현."""

    def upsert(self, saved: SavedCourse) -> None:
        """(부부, 코스) 한 건으로 넣거나 날짜 · 담은 시각을 바꿈."""
        self._exec(
            "INSERT INTO saved_course (couple_id, course_id, planned_date, saved_at) VALUES (:cp, :c, :d, :at) "
            "ON DUPLICATE KEY UPDATE planned_date = VALUES(planned_date), saved_at = VALUES(saved_at)",
            {"cp": saved.couple_id, "c": saved.course_id, "d": saved.planned_date, "at": to_db(saved.saved_at)},
        )

    def list_by_couple(self, couple_id: str) -> list[SavedCourse]:
        """부부가 담은 코스 목록."""
        rows = self._rows(
            "SELECT couple_id, course_id, planned_date, saved_at FROM saved_course WHERE couple_id = :cp",
            {"cp": couple_id},
        )
        return [
            SavedCourse(r["couple_id"], r["course_id"], r["planned_date"], from_db_required(r["saved_at"]))
            for r in rows
        ]

    def delete_by_couple(self, couple_id: str) -> int:
        """부부가 담은 코스를 모두 지움. 반환값: 지운 수."""
        return int(self._exec("DELETE FROM saved_course WHERE couple_id = :cp", {"cp": couple_id}).rowcount)


class MariaDbInterestRepository(SqlRepository, InterestRepositoryPort):
    """InterestRepositoryPort 구현."""

    def add_if_absent(self, couple_id: str, feature_code: str, recorded_at: datetime) -> bool:
        """(부부, 기능) 한 번만 기록함. 반환값: 새로 기록했으면 True."""
        result = self._exec(
            "INSERT IGNORE INTO pass_interest (couple_id, feature_code, recorded_at) VALUES (:cp, :f, :at)",
            {"cp": couple_id, "f": feature_code, "at": to_db(recorded_at)},
        )
        return result.rowcount == 1

    def delete_by_couple(self, couple_id: str) -> int:
        """부부의 관심 기록을 모두 지움. 반환값: 지운 수."""
        return int(self._exec("DELETE FROM pass_interest WHERE couple_id = :cp", {"cp": couple_id}).rowcount)


class MariaDbShelterReportRepository(SqlRepository, ShelterReportRepositoryPort):
    """ShelterReportRepositoryPort 구현. 처리 전 묶음은 (쉼터, 종류)당 1개로 고정됨(uk_report_open)."""

    _BUMP = (
        "UPDATE shelter_report_group SET report_count = report_count + 1, last_reported_at = :at "
        "WHERE shelter_id = :s AND report_type = :t AND resolved_at IS NULL"
    )

    def add_or_increment(self, group_id: str, shelter_id: str, report_type: ReportType, at: datetime) -> None:
        """처리 전 같은 쉼터 · 같은 종류 묶음이 있으면 횟수 +1, 없으면 group_id로 새 묶음을 만듦."""
        params = {"s": shelter_id, "t": report_type.value, "at": to_db(at)}
        if self._exec(self._BUMP, params).rowcount:
            return
        try:
            with self._uow.connection().begin_nested():
                self._exec(
                    "INSERT INTO shelter_report_group (report_group_id, shelter_id, report_type, report_count, "
                    "first_reported_at, last_reported_at) VALUES (:g, :s, :t, 1, :at, :at)",
                    {**params, "g": group_id},
                )
        except IntegrityError:  # 동시에 같은 묶음을 만든 경쟁에서 진 쪽은 횟수만 올림
            self._exec(self._BUMP, params)

    def list_pending(self) -> list[ReportGroup]:
        """처리 전 제보 묶음 전체(마지막 제보가 늦은 순)."""
        rows = self._rows(
            "SELECT report_group_id, shelter_id, report_type, report_count, first_reported_at, last_reported_at, "
            "resolved_at FROM shelter_report_group WHERE resolved_at IS NULL ORDER BY last_reported_at DESC"
        )
        return [
            ReportGroup(
                r["report_group_id"],
                r["shelter_id"],
                ReportType(r["report_type"]),
                r["report_count"],
                from_db_required(r["first_reported_at"]),
                from_db_required(r["last_reported_at"]),
                from_db(r["resolved_at"]),
            )
            for r in rows
        ]

    def existing_group_ids(self, shelter_id: str, group_ids: list[str]) -> set[str]:
        """주어진 번호 중 이 쉼터의 제보 묶음(처리 전 · 후 모두)으로 실제 있는 번호만 돌려줌."""
        found: set[str] = set()
        for group_id in dict.fromkeys(group_ids):
            rows = self._rows(
                "SELECT report_group_id FROM shelter_report_group WHERE report_group_id = :g AND shelter_id = :s",
                {"g": group_id, "s": shelter_id},
            )
            found.update(str(r["report_group_id"]) for r in rows)
        return found

    def resolve(self, shelter_id: str, group_ids: list[str], operator_id: str, at: datetime) -> int:
        """쉼터의 처리 전 묶음 중 지정한 것을 처리 완료로 표시함. 반환값: 처리한 수."""
        done = 0
        for group_id in dict.fromkeys(group_ids):
            done += int(
                self._exec(
                    "UPDATE shelter_report_group SET resolved_by = :o, resolved_at = :at "
                    "WHERE report_group_id = :g AND shelter_id = :s AND resolved_at IS NULL",
                    {"o": operator_id, "at": to_db(at), "g": group_id, "s": shelter_id},
                ).rowcount
            )
        return done

    def save_daily_check(self, result: DailyCheckResult) -> bool:
        """일일 점검 결과를 run_id 멱등으로 저장함. 반환값: 새로 저장했으면 True."""
        inserted = self._exec(
            "INSERT IGNORE INTO daily_shelter_check (run_id, checked_on, recent_check_ratio, overdue_shelter_ids) "
            "VALUES (:r, :d, :ratio, :ids)",
            {
                "r": result.run_id,
                "d": result.checked_on,
                "ratio": round(result.recent_check_ratio, 4),
                "ids": json_dump(result.overdue_shelter_ids),
            },
        )
        return inserted.rowcount == 1

    def latest_daily_check(self) -> DailyCheckResult | None:
        """가장 최근 일일 점검 결과. 없으면 None."""
        r = self._row(
            "SELECT run_id, checked_on, recent_check_ratio, overdue_shelter_ids FROM daily_shelter_check "
            "ORDER BY checked_on DESC, created_at DESC LIMIT 1"
        )
        if r is None:
            return None
        checked_on: date = r["checked_on"]
        return DailyCheckResult(
            r["run_id"], checked_on, float(r["recent_check_ratio"]), list(json_load(r["overdue_shelter_ids"]) or [])
        )
