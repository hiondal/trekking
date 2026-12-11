"""날씨 구간 · 계절 · 저장값 유효 판정 규칙(UFR-CRSE-040)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.domain.entities import WeatherReading, WeatherSnapshot
from app.domain.enums import Season, WeatherBand


@dataclass(frozen=True)
class WeatherThresholds:
    """날씨 구간 판정 기준(설정 표 weather_thresholds)."""

    hot_temp_c: float
    cold_temp_c: float
    rain_probability_percent: int
    windy_speed_ms: float


def classify_band(reading: WeatherReading, thresholds: WeatherThresholds) -> WeatherBand:
    """예보 수치를 날씨 구간으로 바꿈.

    방법: 비(강수 형태 있음 또는 강수확률 기준 이상) → 강풍 → 더위 → 추위 → 그 밖은 MILD 순으로 판정함.
    걷기 위험이 큰 쪽을 먼저 봄.
    """
    if reading.has_precipitation or (
        reading.max_precip_probability is not None
        and reading.max_precip_probability >= thresholds.rain_probability_percent
    ):
        return WeatherBand.RAINY
    if reading.max_wind_speed_ms is not None and reading.max_wind_speed_ms >= thresholds.windy_speed_ms:
        return WeatherBand.WINDY
    if reading.max_temperature_c is not None and reading.max_temperature_c >= thresholds.hot_temp_c:
        return WeatherBand.HOT
    if reading.min_temperature_c is not None and reading.min_temperature_c <= thresholds.cold_temp_c:
        return WeatherBand.COLD
    return WeatherBand.MILD


def season_of(day: date, season_months: dict[str, list[int]]) -> Season:
    """날짜의 계절을 설정 표 season_months(계절 → 달 목록)로 정함.

    예외: 어느 계절에도 없는 달이면 ValueError(설정 누락)를 발생시킴.
    """
    for season, months in season_months.items():
        if day.month in months:
            return Season(season)
    raise ValueError(f"계절 설정에 없는 달: {day.month}")


def is_snapshot_valid(snapshot: WeatherSnapshot, now: datetime, valid_hours: int) -> bool:
    """저장값이 유효 시간(설정값, 기본 3시간) 안인지 판정함. 기준은 저장 시각임."""
    return now - snapshot.saved_at <= timedelta(hours=valid_hours)


def latest_forecast_base(now_local: datetime, base_hours: list[int], publish_delay_minutes: int) -> datetime:
    """지금 받을 수 있는 가장 최근 단기예보 발표 시각(지역 시각)을 계산함.

    인자: base_hours는 발표 시(예 2 · 5 · 8 …), publish_delay_minutes는 발표 뒤 자료가 올라오기까지 기다릴 분.
    반환값: 오늘 첫 발표 전이면 어제 마지막 발표 시각임.
    """
    available = now_local - timedelta(minutes=publish_delay_minutes)
    candidates = [h for h in sorted(base_hours) if h <= available.hour]
    if candidates:
        return available.replace(hour=candidates[-1], minute=0, second=0, microsecond=0)
    previous = available - timedelta(days=1)
    return previous.replace(hour=max(base_hours), minute=0, second=0, microsecond=0)
