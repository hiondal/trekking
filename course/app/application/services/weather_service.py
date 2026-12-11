"""날씨 구간 서비스: 메인 경로 Cache-Aside 조회와 정기 갱신(E-4 발행)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.application.models.common import DependencyUnavailableError
from app.application.ports import ClockPort, ConfigPort, OutboxPort, UnitOfWorkPort, WeatherApiPort, WeatherCachePort
from app.application.services.common import iso, new_event
from app.application.services.policy import CoursePolicy, load_policy
from app.domain.entities import WeatherReading, WeatherSnapshot
from app.domain.enums import OutboxChannel, WeatherStatus
from app.domain.weather_rules import classify_band, is_snapshot_valid

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WeatherResolution:
    """메인 경로 날씨 결정 결과(저장값 · 상태)."""

    snapshot: WeatherSnapshot | None
    status: WeatherStatus


@dataclass(frozen=True)
class RefreshSummary:
    """정기 갱신 결과(지역 수 · 성공 · 실패 · 구간 바뀜)."""

    regions: int
    succeeded: int
    failed: int
    band_changed: int


class WeatherService:
    """날씨 구간 결정 · 갱신을 맡음.

    바깥 호출은 WeatherApiPort에, 저장은 WeatherCachePort에 맡김. 구현체 생성은 bootstrap이 맡음.
    """

    def __init__(
        self,
        cache: WeatherCachePort,
        api: WeatherApiPort,
        outbox: OutboxPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._cache, self._api, self._outbox, self._uow = cache, api, outbox, uow
        self._clock, self._config = clock, config

    def _snapshot_from(self, region_code: str, reading: WeatherReading, policy: CoursePolicy) -> WeatherSnapshot:
        now = self._clock.now()
        return WeatherSnapshot(
            region_code=region_code,
            weather_band=classify_band(reading, policy.weather_thresholds),
            season=policy.season(policy.local_today(now)),
            has_severe_warning=bool(reading.warning_types),
            warning_types=list(reading.warning_types),
            base_time=reading.base_time,
            saved_at=now,
        )

    def resolve_for_main(self, region_code: str, policy: CoursePolicy) -> WeatherResolution:
        """메인 경로 날씨를 정함(UFR-CRSE-040).

        방법: 유효 시간(설정 weather_valid_hours) 안 저장값이면 CACHED. 없거나 지났으면 기상청을 재시도 없이
        1회(설정 weather_main_timeout_seconds) 부르고 성공하면 저장 · FRESH. 실패하면 저장값 없음 → UNAVAILABLE,
        지난 저장값 → EXPIRED(특보를 '없음'으로 바꾸지 않도록 지난 값의 특보는 그대로 둠).
        부수효과: 기상청 성공 시 지역 저장값을 덮어씀(트랜잭션은 바깥 호출 뒤에 따로 엶).
        """
        with self._uow.transaction():
            snapshot = self._cache.get_snapshot(region_code)
            grid = self._cache.get_grid(region_code)
        now = self._clock.now()
        if snapshot is not None and is_snapshot_valid(snapshot, now, int(policy.value("weather_valid_hours"))):
            return WeatherResolution(snapshot, WeatherStatus.CACHED)
        if grid is None:
            return WeatherResolution(snapshot, WeatherStatus.EXPIRED if snapshot else WeatherStatus.UNAVAILABLE)
        try:
            reading = self._api.fetch(
                region_code, grid[0], grid[1], float(policy.value("weather_main_timeout_seconds"))
            )
        except DependencyUnavailableError as exc:
            logger.warning("메인 경로 기상청 실패(region=%s): %s", region_code, exc)
            return WeatherResolution(snapshot, WeatherStatus.EXPIRED if snapshot else WeatherStatus.UNAVAILABLE)
        fresh = self._snapshot_from(region_code, reading, policy)
        with self._uow.transaction():
            self._save_and_notify(snapshot, fresh)
        return WeatherResolution(fresh, WeatherStatus.FRESH)

    def _save_and_notify(self, previous: WeatherSnapshot | None, fresh: WeatherSnapshot) -> bool:
        """저장값을 덮어쓰고, 구간 · 계절이 바뀌었으면 E-4 WeatherBandChanged를 적재함. 반환값: 바뀌었으면 True."""
        self._cache.save_snapshot(fresh)
        changed = previous is None or (previous.weather_band, previous.season) != (fresh.weather_band, fresh.season)
        if changed:
            payload = {
                "region_code": fresh.region_code,
                "weather_band": fresh.weather_band.value,
                "season": fresh.season.value,
                "base_time": iso(fresh.base_time),
            }
            self._outbox.append(new_event("WeatherBandChanged", payload, OutboxChannel.SERVICE_EVENT, fresh.saved_at))
        return changed

    def refresh_all(self) -> RefreshSummary:
        """모든 지역 날씨를 정기 갱신함(재시도 설정 weather_job_retry_count, 제한 weather_job_timeout_seconds).

        방법: 지역마다 따로 부르고, 실패한 지역은 마지막 저장값을 그대로 둠(다른 지역 진행).
        부수효과: 저장값 덮어쓰기, 구간이 바뀐 지역만 E-4 적재.
        """
        policy = load_policy(self._config)
        with self._uow.transaction():
            regions = self._cache.list_regions()
        attempts = 1 + int(policy.value("weather_job_retry_count"))
        timeout = float(policy.value("weather_job_timeout_seconds"))
        succeeded = failed = changed = 0
        for region_code, grid_x, grid_y in regions:
            reading = None
            for attempt in range(attempts):
                try:
                    reading = self._api.fetch(region_code, grid_x, grid_y, timeout)
                    break
                except DependencyUnavailableError as exc:
                    logger.warning("날씨 갱신 실패(region=%s, 시도 %d): %s", region_code, attempt + 1, exc)
            if reading is None:
                failed += 1
                continue
            fresh = self._snapshot_from(region_code, reading, policy)
            with self._uow.transaction():
                previous = self._cache.get_snapshot(region_code)
                if self._save_and_notify(previous, fresh):
                    changed += 1
            succeeded += 1
        return RefreshSummary(len(regions), succeeded, failed, changed)
