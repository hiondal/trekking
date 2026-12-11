"""기상청 단기예보 · 기상특보 어댑터(EXT-06, 공공데이터포털). 원문을 날씨 수치로 바꿈(ACL)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

from app.application.models.common import DependencyUnavailableError
from app.application.ports import ClockPort, WeatherApiPort
from app.domain.entities import WeatherReading
from app.domain.enums import WarningType
from app.domain.weather_rules import latest_forecast_base
from app.infrastructure.public_data_client import PublicDataClient, items_of

KMA_TZ = timezone(timedelta(hours=9))  # 기상청 발표 시각 기준 시간대(한국 표준시, 외부 API 규약)
FORECAST_BASE_HOURS = [2, 5, 8, 11, 14, 17, 20, 23]  # 단기예보 발표 시각(외부 API 규약)
FORECAST_PUBLISH_DELAY_MINUTES = 10  # 발표 뒤 자료가 올라오기까지(외부 API 규약)
FORECAST_ROWS = 1500  # 한 번에 받을 예보 항목 수(발표 한 번이 약 1,000건: 실측 1,016건, 5일치)
FORECAST_OPERATION = "VilageFcstInfoService_2.0/getVilageFcst"
WARNING_OPERATION = "WthrWrnInfoService/getWthrWrnList"
WARNING_KEYWORDS = {"호우": WarningType.HEAVY_RAIN, "강풍": WarningType.STRONG_WIND, "폭염": WarningType.HEAT_WAVE}
WARNING_CLEARED = "해제"


class KmaWeatherClient(WeatherApiPort):
    """WeatherApiPort를 공공데이터포털 기상청 API로 구현함. 호출은 3초 안에 끝내고 재시도하지 않음(서비스가 정함)."""

    def __init__(self, client: PublicDataClient, base_url: str, warning_station_id: str, clock: ClockPort):
        self._client, self._base_url, self._station, self._clock = (
            client,
            base_url.rstrip("/"),
            warning_station_id,
            clock,
        )

    def fetch(self, region_code: str, grid_x: int, grid_y: int, timeout_seconds: float) -> WeatherReading:
        """격자 예보와 지역 특보를 읽어 수치로 바꿈.

        예외: 오류 · 시간 초과 · 차단기 열림이면 DependencyUnavailableError. 특보를 못 읽으면 '없음'으로 바꾸지 않고
        전체를 실패로 알림(안전 우선).
        """
        now_local = self._clock.now().astimezone(KMA_TZ)
        base = latest_forecast_base(now_local, FORECAST_BASE_HOURS, FORECAST_PUBLISH_DELAY_MINUTES)
        forecast = self._client.get(
            f"{self._base_url}/{FORECAST_OPERATION}",
            {
                "pageNo": 1,
                "numOfRows": FORECAST_ROWS,
                "dataType": "JSON",
                "base_date": base.strftime("%Y%m%d"),
                "base_time": base.strftime("%H%M"),
                "nx": grid_x,
                "ny": grid_y,
            },
            timeout_seconds,
        )
        warnings = self._client.get(
            f"{self._base_url}/{WARNING_OPERATION}",
            {
                "pageNo": 1,
                "numOfRows": 100,
                "dataType": "JSON",
                "stnId": self._station,
                "fromTmFc": (now_local.date() - timedelta(days=1)).strftime("%Y%m%d"),
                "toTmFc": now_local.date().strftime("%Y%m%d"),
            },
            timeout_seconds,
        )
        return self._to_reading(items_of(forecast), items_of(warnings), base, now_local.date())

    @staticmethod
    def _numbers(items: list[dict], category: str, day: date) -> list[float]:
        wanted = day.strftime("%Y%m%d")
        values: list[float] = []
        for item in items:
            if item.get("category") == category and item.get("fcstDate") == wanted:
                try:
                    values.append(float(item["fcstValue"]))
                except KeyError, ValueError:
                    continue
        return values

    def _to_reading(self, forecast: list[dict], warnings: list[dict], base: datetime, day: date) -> WeatherReading:
        if not forecast:
            raise DependencyUnavailableError("기상청 예보 항목 없음")
        temps = self._numbers(forecast, "TMP", day)
        highs = self._numbers(forecast, "TMX", day) or temps
        lows = self._numbers(forecast, "TMN", day) or temps
        pops = self._numbers(forecast, "POP", day)
        winds = self._numbers(forecast, "WSD", day)
        precip_types = [v for v in self._numbers(forecast, "PTY", day) if v != 0]
        return WeatherReading(
            base_time=base.astimezone(UTC),
            max_temperature_c=max(highs) if highs else None,
            min_temperature_c=min(lows) if lows else None,
            max_precip_probability=int(max(pops)) if pops else None,
            has_precipitation=bool(precip_types),
            max_wind_speed_ms=max(winds) if winds else None,
            warning_types=self._active_warnings(warnings),
        )

    @staticmethod
    def _active_warnings(items: list[dict]) -> list[WarningType]:
        """종류별로 가장 최근 발표 제목을 보고, 해제가 아니면 발효 중으로 봄."""
        latest: dict[WarningType, tuple[str, bool]] = {}
        for item in items:
            title = str(item.get("title", ""))
            issued = f"{item.get('tmFc', '')}-{item.get('tmSeq', '')}"
            for keyword, kind in WARNING_KEYWORDS.items():
                if keyword in title and (kind not in latest or issued > latest[kind][0]):
                    latest[kind] = (issued, WARNING_CLEARED not in title)
        return [kind for kind, (_, active) in latest.items() if active]
