"""지역 날씨 격자 · 저장값 저장소(weather_grid · weather_snapshot 표, Cache-Aside 저장소)."""

from __future__ import annotations

from app.application.ports import WeatherCachePort
from app.domain.entities import WeatherSnapshot
from app.domain.enums import Season, WarningType, WeatherBand
from app.infrastructure.database import SqlRepository, from_db_required, json_dump, json_load, to_db


class MariaDbWeatherCache(SqlRepository, WeatherCachePort):
    """WeatherCachePort 구현."""

    def list_regions(self) -> list[tuple[str, int, int]]:
        """(지역 코드, 격자 X, 격자 Y) 목록."""
        rows = self._rows("SELECT region_code, grid_x, grid_y FROM weather_grid ORDER BY region_code")
        return [(r["region_code"], r["grid_x"], r["grid_y"]) for r in rows]

    def get_grid(self, region_code: str) -> tuple[int, int] | None:
        """지역 격자 좌표. 없는 지역이면 None."""
        row = self._row("SELECT grid_x, grid_y FROM weather_grid WHERE region_code = :r", {"r": region_code})
        return (row["grid_x"], row["grid_y"]) if row else None

    def get_candidate_version(self, region_code: str) -> int:
        """지역 후보 판 번호. 없는 지역이면 0."""
        row = self._row("SELECT candidate_version FROM weather_grid WHERE region_code = :r", {"r": region_code})
        return int(row["candidate_version"]) if row else 0

    def bump_candidate_version(self, region_code: str) -> int:
        """지역 후보 판 번호를 행 잠금 뒤 1 올리고 새 값을 돌려줌. 없는 지역이면 0."""
        row = self._row(
            "SELECT candidate_version FROM weather_grid WHERE region_code = :r FOR UPDATE", {"r": region_code}
        )
        if row is None:
            return 0
        version = int(row["candidate_version"]) + 1
        self._exec(
            "UPDATE weather_grid SET candidate_version = :v WHERE region_code = :r", {"v": version, "r": region_code}
        )
        return version

    def get_snapshot(self, region_code: str) -> WeatherSnapshot | None:
        """지역 날씨 저장값. 없으면 None."""
        r = self._row(
            "SELECT region_code, weather_band, season, has_severe_warning, warning_types, base_time, saved_at "
            "FROM weather_snapshot WHERE region_code = :r",
            {"r": region_code},
        )
        if r is None:
            return None
        return WeatherSnapshot(
            region_code=r["region_code"],
            weather_band=WeatherBand(r["weather_band"]),
            season=Season(r["season"]),
            has_severe_warning=bool(r["has_severe_warning"]),
            warning_types=[WarningType(w) for w in json_load(r["warning_types"]) or []],
            base_time=from_db_required(r["base_time"]),
            saved_at=from_db_required(r["saved_at"]),
        )

    def save_snapshot(self, snapshot: WeatherSnapshot) -> None:
        """지역 날씨 저장값을 덮어씀."""
        self._exec(
            "INSERT INTO weather_snapshot (region_code, weather_band, season, has_severe_warning, warning_types, "
            "base_time, saved_at) VALUES (:r, :b, :s, :w, :t, :bt, :sa) "
            "ON DUPLICATE KEY UPDATE weather_band = VALUES(weather_band), season = VALUES(season), "
            "has_severe_warning = VALUES(has_severe_warning), warning_types = VALUES(warning_types), "
            "base_time = VALUES(base_time), saved_at = VALUES(saved_at)",
            {
                "r": snapshot.region_code,
                "b": snapshot.weather_band.value,
                "s": snapshot.season.value,
                "w": int(snapshot.has_severe_warning),
                "t": json_dump([w.value for w in snapshot.warning_types]),
                "bt": to_db(snapshot.base_time),
                "sa": to_db(snapshot.saved_at),
            },
        )
