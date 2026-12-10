"""RecommendRepositoryPort 구현(ai_recommend_db: 부부 입력 · 후보 · 날씨 구간 · 걷기 이력 · 결과 · 비교 묶음)."""
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.application.models import AiRecommendError, ProfileOrder, RecomputeTarget
from app.application.ports import RecommendRepositoryPort
from app.domain import recommend_rules
from app.domain.entities import (
    CoupleInput,
    CourseCandidate,
    InputVersion,
    RankingInput,
    Recommendation,
    WalkRecord,
)
from app.domain.enums import Season, WeatherBand
from app.infrastructure.mariadb_unit_of_work import SessionFactory, from_db_time, to_db_time


def _float(value: Decimal | float | None) -> float | None:
    return None if value is None else float(value)


def candidate_from_row(row: Any) -> CourseCandidate:
    """course_candidate 행을 도메인 후보로 바꿈."""
    names = row.facility_names
    facility = json.loads(names) if isinstance(names, str) else list(names or [])
    checked: date | None = row.last_checked_date
    return CourseCandidate(
        course_id=row.course_id, distance_km=_float(row.distance_km),
        standard_walk_minutes=row.standard_walk_minutes, ascent_level=row.ascent_level, stair_level=row.stair_level,
        shelter_count=row.shelter_count, average_shelter_interval_minutes=_float(row.average_shelter_interval_minutes),
        max_shelter_interval_minutes=row.max_shelter_interval_minutes, last_checked_date=checked,
        facility_names=[str(name) for name in facility])


class MariaDbRecommendRepository(RecommendRepositoryPort):
    """부부 · 지역 단위 데이터를 다룸. couple_input 갱신은 INSERT ... ON DUPLICATE KEY UPDATE만 씀
    (REPLACE INTO는 FK ON DELETE CASCADE로 이력 · 결과가 함께 지워져 금지)."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def find_profile_order(self, pseudonym_id: str) -> ProfileOrder:
        """저장 프로필 판 · 철회한 동의 판을 읽음."""
        with self._session_factory() as conn:
            profile = conn.execute(text("SELECT profile_version FROM couple_input WHERE pseudonym_id = :p"),
                                   {"p": pseudonym_id}).scalar()
            withdrawn = conn.execute(
                text("SELECT withdrawn_consent_version FROM consent_withdrawal WHERE pseudonym_id = :p"),
                {"p": pseudonym_id}).scalar()
        return ProfileOrder(stored_profile_version=profile, withdrawn_consent_version=withdrawn)

    def save_couple_input(self, couple: CoupleInput) -> None:
        """부부 입력 저장 · 갱신(이력 판은 유지)."""
        with self._session_factory() as conn:
            conn.execute(text(
                "INSERT INTO couple_input (pseudonym_id, weaker_fitness_level, age_band, region_code, consent_version,"
                " profile_version, history_version) VALUES (:p, :f, :a, :r, :c, :v, :h)"
                " ON DUPLICATE KEY UPDATE weaker_fitness_level = VALUES(weaker_fitness_level),"
                " age_band = VALUES(age_band), region_code = VALUES(region_code),"
                " consent_version = VALUES(consent_version), profile_version = VALUES(profile_version)"),
                {"p": couple.pseudonym_id, "f": couple.weaker_fitness_level, "a": couple.age_band,
                 "r": couple.region_code, "c": couple.consent_version, "v": couple.profile_version,
                 "h": couple.history_version})

    def list_candidate_regions(self) -> list[str]:
        """후보를 받은 적 있는 지역."""
        with self._session_factory() as conn:
            rows = conn.execute(text(
                "SELECT region_code FROM region_weather_band WHERE candidate_version > 0 ORDER BY region_code"))
            return [row.region_code for row in rows]

    def get_candidate_version(self, region_code: str) -> int | None:
        """지역 후보 판(0 = 받은 적 없음 → None)."""
        with self._session_factory() as conn:
            version = conn.execute(text("SELECT candidate_version FROM region_weather_band WHERE region_code = :r"
                                        " FOR UPDATE"), {"r": region_code}).scalar()
        return int(version) if version else None

    def replace_candidates(self, region_code: str, candidates: list[CourseCandidate], candidate_version: int) -> None:
        """지역 후보 통째 교체 + 지역 단위 표에 판 번호 기록."""
        with self._session_factory() as conn:
            conn.execute(text("DELETE FROM course_candidate WHERE region_code = :r"), {"r": region_code})
            if candidates:
                conn.execute(text(
                    "INSERT INTO course_candidate (region_code, course_id, distance_km, standard_walk_minutes,"
                    " ascent_level, stair_level, shelter_count, average_shelter_interval_minutes,"
                    " max_shelter_interval_minutes, last_checked_date, facility_names)"
                    " VALUES (:r, :c, :d, :m, :a, :s, :n, :avg, :mx, :chk, :f)"),
                    [{"r": region_code, "c": item.course_id, "d": item.distance_km, "m": item.standard_walk_minutes,
                      "a": item.ascent_level, "s": item.stair_level, "n": item.shelter_count,
                      "avg": item.average_shelter_interval_minutes, "mx": item.max_shelter_interval_minutes,
                      "chk": item.last_checked_date, "f": json.dumps(item.facility_names, ensure_ascii=False)}
                     for item in candidates])
            conn.execute(text(
                "INSERT INTO region_weather_band (region_code, candidate_version) VALUES (:r, :v)"
                " ON DUPLICATE KEY UPDATE candidate_version = VALUES(candidate_version)"),
                {"r": region_code, "v": candidate_version})

    def save_weather_band(self, region_code: str, weather_band: WeatherBand, season: Season,
                          base_time: datetime) -> bool:
        """더 새 기준 시각일 때만 날씨 구간 갱신. 행 잠금 뒤 비교함."""
        stored_base = to_db_time(base_time)
        with self._session_factory() as conn:
            current = conn.execute(text("SELECT base_time FROM region_weather_band WHERE region_code = :r FOR UPDATE"),
                                   {"r": region_code}).first()
            if current is not None and current.base_time is not None and current.base_time >= stored_base:
                return False
            conn.execute(text(
                "INSERT INTO region_weather_band (region_code, weather_band, season, base_time)"
                " VALUES (:r, :w, :s, :b) ON DUPLICATE KEY UPDATE weather_band = VALUES(weather_band),"
                " season = VALUES(season), base_time = VALUES(base_time)"),
                {"r": region_code, "w": weather_band.value, "s": season.value, "b": stored_base})
        return True

    def record_walk(self, record: WalkRecord) -> bool:
        """걷기 이력 저장(E-5 · E-6 값 합치기) + 이력 판 + 1. 부부 입력이 없으면 False."""
        with self._session_factory() as conn:
            exists = conn.execute(text("SELECT 1 FROM couple_input WHERE pseudonym_id = :p FOR UPDATE"),
                                  {"p": record.pseudonym_id}).first()
            if exists is None:
                return False
            conn.execute(text(
                "INSERT INTO walk_record (outing_id, pseudonym_id, course_id, completed_to_end, rest_count, liked)"
                " VALUES (:o, :p, :c, :done, :rest, :liked) ON DUPLICATE KEY UPDATE"
                " completed_to_end = COALESCE(VALUES(completed_to_end), completed_to_end),"
                " rest_count = COALESCE(VALUES(rest_count), rest_count), liked = (liked OR VALUES(liked))"),
                {"o": record.outing_id, "p": record.pseudonym_id, "c": record.course_id,
                 "done": record.completed_to_end, "rest": record.rest_count, "liked": record.liked})
            conn.execute(text("UPDATE couple_input SET history_version = history_version + 1 WHERE pseudonym_id = :p"),
                         {"p": record.pseudonym_id})
        return True

    def list_recompute_targets(self, region_code: str | None, pseudonym_id: str | None) -> list[RecomputeTarget]:
        """부부 입력이 있는 (부부, 지역) 대상. 부부만 주면 입력 지역 + 기존 결과 지역."""
        sql = ("SELECT ci.pseudonym_id, ci.region_code FROM couple_input ci WHERE ci.region_code IS NOT NULL"
               " UNION SELECT rr.pseudonym_id, rr.region_code FROM recommendation_result rr"
               " JOIN couple_input ci2 ON ci2.pseudonym_id = rr.pseudonym_id")
        conditions, params = [], {}
        if region_code is not None:
            conditions.append("t.region_code = :r")
            params["r"] = region_code
        if pseudonym_id is not None:
            conditions.append("t.pseudonym_id = :p")
            params["p"] = pseudonym_id
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        with self._session_factory() as conn:
            rows = conn.execute(text(f"SELECT DISTINCT t.pseudonym_id, t.region_code FROM ({sql}) t{where}"
                                     " ORDER BY t.pseudonym_id, t.region_code"), params)
            return [RecomputeTarget(pseudonym_id=row.pseudonym_id, region_code=row.region_code) for row in rows]

    def load_ranking_input(self, pseudonym_id: str, region_code: str) -> RankingInput | None:
        """현재 입력 묶음. 부부 입력 · 날씨 구간 · 후보 판 중 하나라도 없으면 None."""
        with self._session_factory() as conn:
            couple = conn.execute(text("SELECT * FROM couple_input WHERE pseudonym_id = :p"),
                                  {"p": pseudonym_id}).first()
            region = conn.execute(text("SELECT * FROM region_weather_band WHERE region_code = :r"),
                                  {"r": region_code}).first()
            if couple is None or region is None or region.weather_band is None or not region.candidate_version:
                return None
            candidates = [candidate_from_row(row) for row in conn.execute(
                text("SELECT * FROM course_candidate WHERE region_code = :r ORDER BY course_id"), {"r": region_code})]
            history = [WalkRecord(outing_id=row.outing_id, pseudonym_id=row.pseudonym_id, course_id=row.course_id,
                                  completed_to_end=None if row.completed_to_end is None else bool(row.completed_to_end),
                                  rest_count=row.rest_count, liked=bool(row.liked))
                       for row in conn.execute(text("SELECT * FROM walk_record WHERE pseudonym_id = :p"
                                                    " ORDER BY outing_id"), {"p": pseudonym_id})]
        couple_input = CoupleInput(
            pseudonym_id=couple.pseudonym_id, weaker_fitness_level=couple.weaker_fitness_level,
            age_band=couple.age_band, region_code=couple.region_code, consent_version=couple.consent_version,
            profile_version=couple.profile_version, history_version=couple.history_version)
        weather_at = from_db_time(region.base_time)
        if weather_at is None:
            return None
        version = InputVersion(profile_version=couple.profile_version, candidate_version=region.candidate_version,
                               weather_band_at=weather_at, history_version=couple.history_version)
        return RankingInput(couple=couple_input, region_code=region_code, candidates=candidates,
                            weather_band=WeatherBand(region.weather_band), season=Season(region.season),
                            history=history, input_version=version)

    def exists_result(self, pseudonym_id: str, region_code: str, input_version: InputVersion) -> bool:
        """같은 입력 판 묶음 결과가 있는지(uk_recommendation_result_input)."""
        with self._session_factory() as conn:
            found = conn.execute(text(
                "SELECT 1 FROM recommendation_result WHERE pseudonym_id = :p AND region_code = :r"
                " AND profile_version = :pv AND candidate_version = :cv AND weather_band_at = :w"
                " AND history_version = :hv"),
                {"p": pseudonym_id, "r": region_code, "pv": input_version.profile_version,
                 "cv": input_version.candidate_version, "w": to_db_time(input_version.weather_band_at),
                 "hv": input_version.history_version}).first()
        return found is not None

    def get_or_assign_comparison_group(self, pseudonym_id: str, ratio: float) -> bool:
        """비교 묶음 배정(한 번 정하면 그대로)."""
        with self._session_factory() as conn:
            stored = conn.execute(text(
                "SELECT in_comparison_group FROM comparison_group_assignment WHERE pseudonym_id = :p"),
                {"p": pseudonym_id}).scalar()
            if stored is not None:
                return bool(stored)
            assigned = recommend_rules.assign_comparison_group(pseudonym_id, ratio)
            conn.execute(text("INSERT IGNORE INTO comparison_group_assignment (pseudonym_id, in_comparison_group)"
                              " VALUES (:p, :g)"), {"p": pseudonym_id, "g": assigned})
            return bool(conn.execute(text(
                "SELECT in_comparison_group FROM comparison_group_assignment WHERE pseudonym_id = :p"),
                {"p": pseudonym_id}).scalar())

    def save_result(self, recommendation: Recommendation) -> bool:
        """결과 교체(순위 행 삭제 → 결과 행 갱신 → 순위 행 삽입). 부부 입력이 없으면 False."""
        rec = recommendation
        with self._session_factory() as conn:
            exists = conn.execute(text("SELECT 1 FROM couple_input WHERE pseudonym_id = :p FOR UPDATE"),
                                  {"p": rec.pseudonym_id}).first()
            if exists is None:
                return False
            conn.execute(text("DELETE FROM ranked_course WHERE pseudonym_id = :p AND region_code = :r"),
                         {"p": rec.pseudonym_id, "r": rec.region_code})
            conn.execute(text(
                "INSERT INTO recommendation_result (pseudonym_id, region_code, profile_version, candidate_version,"
                " weather_band_at, history_version, weight_version, computed_at)"
                " VALUES (:p, :r, :pv, :cv, :w, :hv, :wv, :at) ON DUPLICATE KEY UPDATE"
                " profile_version = VALUES(profile_version), candidate_version = VALUES(candidate_version),"
                " weather_band_at = VALUES(weather_band_at), history_version = VALUES(history_version),"
                " weight_version = VALUES(weight_version), computed_at = VALUES(computed_at)"),
                {"p": rec.pseudonym_id, "r": rec.region_code, "pv": rec.input_version.profile_version,
                 "cv": rec.input_version.candidate_version, "w": to_db_time(rec.input_version.weather_band_at),
                 "hv": rec.input_version.history_version, "wv": rec.weight_version,
                 "at": to_db_time(rec.computed_at)})
            if rec.rankings:
                conn.execute(text(
                    "INSERT INTO ranked_course (pseudonym_id, region_code, rank_no, course_id, score, weather_band,"
                    " stage, season, sentence_type) VALUES (:p, :r, :n, :c, :s, :w, :st, :se, :t)"),
                    [{"p": rec.pseudonym_id, "r": rec.region_code, "n": item.rank, "c": item.course_id,
                      "s": round(item.score, 4), "w": item.sentence_key.weather_band.value,
                      "st": item.sentence_key.stage, "se": item.sentence_key.season.value,
                      "t": item.sentence_type.value} for item in rec.rankings])
        return True

    def delete_couple_data(self, pseudonym_id: str, withdrawn_consent_version: int) -> int:
        """부부 5개 표 삭제(자식 표 먼저) + 철회 기록 저장(더 큰 판만 유지)."""
        deleted = 0
        with self._session_factory() as conn:
            for table in ("ranked_course", "recommendation_result", "walk_record", "comparison_group_assignment",
                          "couple_input"):
                result = conn.execute(text(f"DELETE FROM {table} WHERE pseudonym_id = :p"), {"p": pseudonym_id})
                deleted += result.rowcount or 0
            conn.execute(text(
                "INSERT INTO consent_withdrawal (pseudonym_id, withdrawn_consent_version, withdrawn_at)"
                " VALUES (:p, :v, UTC_TIMESTAMP(6)) ON DUPLICATE KEY UPDATE"
                " withdrawn_consent_version = GREATEST(withdrawn_consent_version, VALUES(withdrawn_consent_version)),"
                " withdrawn_at = VALUES(withdrawn_at)"), {"p": pseudonym_id, "v": withdrawn_consent_version})
        return deleted

    def delete_walk_history(self, pseudonym_id: str) -> int:
        """그 부부 walk_record만 삭제 + 이력 판 + 1(부부 입력 · 결과 · 비교 묶음 · 철회 기록은 그대로)."""
        with self._session_factory() as conn:
            result = conn.execute(text("DELETE FROM walk_record WHERE pseudonym_id = :p"), {"p": pseudonym_id})
            conn.execute(text("UPDATE couple_input SET history_version = history_version + 1 WHERE pseudonym_id = :p"),
                         {"p": pseudonym_id})
            return result.rowcount or 0

    def ping(self) -> bool:
        """SELECT 1로 연결 확인. 실패하면 False."""
        try:
            with self._session_factory() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except (AiRecommendError, SQLAlchemyError):
            return False
