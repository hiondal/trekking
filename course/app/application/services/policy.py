"""설정 표 값 → 업무 정책 묶음 변환. 설정 키 이름은 이 파일에만 모아 둠(하드코딩 금지)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.application.models.records import RetentionPolicy
from app.application.ports import ConfigPort
from app.domain.enums import FitnessLevel, Season, SlopeLevel
from app.domain.safety_rules import FitnessLimit, SafetyPolicy
from app.domain.weather_rules import WeatherThresholds, season_of


@dataclass(frozen=True)
class CoursePolicy:
    """코스 서비스 업무 정책(설정 표 스냅숏 한 벌)."""

    raw: dict[str, Any]
    safety: SafetyPolicy
    weather_thresholds: WeatherThresholds
    retention: RetentionPolicy

    def value(self, key: str) -> Any:
        """설정 키 값. 예외: 키가 없으면 KeyError(설정 누락을 숨기지 않음)."""
        return self.raw[key]

    @property
    def local_tz(self) -> timezone:
        """화면 · 일몰 · 날짜 판단에 쓰는 지역 시간대(설정 local_utc_offset_hours)."""
        return timezone(timedelta(hours=int(self.raw["local_utc_offset_hours"])))

    def local_today(self, now: datetime) -> date:
        """UTC 시각을 지역 날짜로 바꿈."""
        return now.astimezone(self.local_tz).date()

    def season(self, day: date) -> Season:
        """날짜의 계절."""
        return season_of(day, self.raw["season_months"])

    def stage_of(self, level: FitnessLevel) -> int:
        """체력 단계 → 문장 조합 키 단계(1 ~ 3)."""
        return int(self.raw["fitness_stage"][level.value])

    @property
    def most_conservative_level(self) -> FitnessLevel:
        """S-1 실패 · 동의 없음일 때 쓰는 가장 보수적 체력 단계."""
        return FitnessLevel(self.raw["most_conservative_fitness_level"])

    def region_label(self, region_code: str) -> str | None:
        """지역 코드의 화면 이름. 설정에 없으면 None."""
        for region in self.raw["regions"]:
            if region["region_code"] == region_code:
                return str(region["label"])
        return None


def build_policy(raw: dict[str, Any]) -> CoursePolicy:
    """설정 표 스냅숏을 정책 묶음으로 바꿈. 예외: 필수 키가 없으면 KeyError."""
    limits = {
        level: FitnessLimit(
            max_walk_minutes=int(v["max_walk_minutes"]),
            max_distance_km=float(v["max_distance_km"]),
            max_slope=SlopeLevel(v["max_slope"]),
        )
        for level, v in raw["fitness_limits"].items()
    }
    safety = SafetyPolicy(
        stale_after_hours=int(raw["control_stale_after_hours"]),
        fire_caution_periods=[(p["start"], p["end"]) for p in raw["fire_caution_periods"]],
        fitness_weights={k: float(v) for k, v in raw["fitness_weights"].items()},
        fitness_limits=limits,
        slope_rank={k: int(v) for k, v in raw["slope_rank"].items()},
    )
    t = raw["weather_thresholds"]
    thresholds = WeatherThresholds(
        hot_temp_c=float(t["hot_temp_c"]),
        cold_temp_c=float(t["cold_temp_c"]),
        rain_probability_percent=int(t["rain_probability_percent"]),
        windy_speed_ms=float(t["windy_speed_ms"]),
    )
    r = raw["retention_days"]
    retention = RetentionPolicy(
        report_group_days=int(r["report_group"]),
        daily_check_days=int(r["daily_check"]),
        manual_check_days=int(r["manual_check"]),
        operation_log_days=int(r["operation_log"]),
        outbox_sent_days=int(r["outbox_sent"]),
        processed_event_days=int(r["processed_event"]),
    )
    return CoursePolicy(raw=raw, safety=safety, weather_thresholds=thresholds, retention=retention)


def load_policy(config: ConfigPort) -> CoursePolicy:
    """설정 포트에서 정책 묶음을 읽음(프로세스 안 캐시 기한 안이면 캐시 값)."""
    return build_policy(config.get_snapshot())


def load_fresh_policy(config: ConfigPort) -> CoursePolicy:
    """설정 표를 캐시 없이 바로 읽어 정책 묶음을 만듦(설정 묶음 발행용)."""
    return build_policy(config.get_fresh_snapshot())
