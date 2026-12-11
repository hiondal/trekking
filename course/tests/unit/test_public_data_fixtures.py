"""실제 공공데이터 응답 견본(인증키 가림)으로 어댑터 변환을 확인하는 시험. HTTP는 대체 전송."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from app.application.models.common import DependencyUnavailableError
from app.infrastructure.kma_weather_client import FORECAST_ROWS, KmaWeatherClient
from app.infrastructure.public_data_client import PublicDataClient
from app.infrastructure.public_trail_catalogs import DurunubiTrailCatalog, ForestTrailCatalog
from app.infrastructure.resilience import CircuitBreaker

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "public"
NOW = datetime(2026, 12, 11, 13, 5, tzinfo=UTC)  # 한국 시각 22:05, 단기예보 기준 시각은 20:00이 됨
GATEWAY_NOT_REGISTERED = {
    "OpenAPI_ServiceResponse": {
        "cmmMsgHeader": {
            "errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR",
            "returnAuthMsg": "등록되지 않은 서비스키",
            "returnReasonCode": "30",
        }
    }
}


class FixedClock:
    def now(self):
        return NOW


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def public_client(handler) -> PublicDataClient:
    return PublicDataClient("k", CircuitBreaker("p", 5, 60), httpx.Client(transport=httpx.MockTransport(handler)))


def test_kma_real_forecast_sample_gives_today_numbers():
    requests: list[httpx.Request] = []

    def handler(request):
        requests.append(request)
        if "getVilageFcst" in str(request.url):
            return httpx.Response(200, text=fixture_text("kma_vilage_fcst.json"))
        return httpx.Response(200, json={"response": {"header": {"resultCode": "00"}, "body": {"items": ""}}})

    kma = KmaWeatherClient(public_client(handler), "https://kma.test/1360000", "109", FixedClock())
    reading = kma.fetch("SEOUL-NORTH", 60, 127, 3.0)
    forecast_request = next(r for r in requests if "getVilageFcst" in str(r.url))
    assert forecast_request.url.params["base_date"] == "20261211" and forecast_request.url.params["base_time"] == "2000"
    assert int(forecast_request.url.params["numOfRows"]) == FORECAST_ROWS
    # 오늘(20261211) 남은 시간대 값만 모음: TMX · TMN은 이 발표에 오늘 몫이 없어 TMP로 대체됨
    assert reading.max_temperature_c is not None and reading.min_temperature_c is not None
    assert reading.max_temperature_c >= reading.min_temperature_c
    assert reading.max_precip_probability == 0 and reading.has_precipitation is False
    assert reading.max_wind_speed_ms is not None and reading.warning_types == []


def test_kma_forecast_sample_total_count_fits_one_page():
    body = json.loads(fixture_text("kma_vilage_fcst.json"))["response"]["body"]
    assert body["totalCount"] <= FORECAST_ROWS  # 쪽 나눔 없이 한 번에 받는 가정이 실제 건수에 맞음


def test_kma_warning_service_not_registered_fails_whole_reading():
    def handler(request):
        if "getVilageFcst" in str(request.url):
            return httpx.Response(200, text=fixture_text("kma_vilage_fcst.json"))
        return httpx.Response(403, json=GATEWAY_NOT_REGISTERED)

    kma = KmaWeatherClient(public_client(handler), "https://kma.test/1360000", "109", FixedClock())
    with pytest.raises(DependencyUnavailableError, match="코드 30") as error:
        kma.fetch("SEOUL-NORTH", 60, 127, 3.0)  # 특보를 못 읽으면 '없음'으로 보지 않음(안전 우선)
    assert "serviceKey" not in str(error.value)  # 오류 메시지에 인증키 · 주소가 없음


def test_forest_real_samples_give_code_from_file_name():
    def handler(request):
        name = "forest_trail_single.json" if request.url.params.get("mntnNm") == "관악산" else "forest_trail_empty.json"
        return httpx.Response(200, text=fixture_text(name))

    catalog = ForestTrailCatalog(
        public_client(handler), "https://f.test", "/1400000/trailInfoService/getforestspatialdataservice"
    )
    single = catalog.fetch("SEOUL-SOUTH", "관악산", 3.0)  # 결과 1건이면 item이 객체로 옴
    assert [(r.trail_ref, r.trail_name, r.kogl_type) for r in single] == [("forest:1105040200", "관악산", 1)]
    assert catalog.fetch("SEOUL-NORTH", "북한", 3.0) == []  # 결과 없음은 items가 빈 문자열


def test_forest_real_list_sample_all_items_converted():
    body = json.loads(fixture_text("forest_trail_list.json"))["response"]["body"]
    names = [i["mntnnm"] for i in body["items"]["item"]]
    catalog = ForestTrailCatalog(
        public_client(lambda request: httpx.Response(200, text=fixture_text("forest_trail_list.json"))),
        "https://f.test",
        "/x",
    )
    records = catalog.fetch("SEOUL-NORTH", "", 3.0)
    assert [r.trail_name for r in records] == names
    assert all(r.trail_ref.startswith("forest:") and r.trail_ref[7:].isdigit() for r in records)


def test_durunubi_real_samples_read_every_page():
    pages: list[str] = []

    def handler(request):
        page = request.url.params["pageNo"]
        pages.append(page)
        return httpx.Response(200, text=fixture_text(f"durunubi_course_list_p{page}.json"))

    catalog = DurunubiTrailCatalog(public_client(handler), "https://d.test", "same-walk", 5)
    result = catalog.fetch("SEOUL-NORTH", "서울", 3.0)  # 서울 코스는 2쪽에만 있음
    assert pages == ["1", "2"]  # 전체 177건이라 2쪽에서 멈춤
    assert result and all(r.trail_ref.startswith("durunubi:T_CRS_") and r.kogl_type == 1 for r in result)


def test_durunubi_max_pages_limits_reading():
    pages: list[str] = []

    def handler(request):
        pages.append(request.url.params["pageNo"])
        return httpx.Response(200, text=fixture_text("durunubi_course_list_p1.json"))

    catalog = DurunubiTrailCatalog(public_client(handler), "https://d.test", "same-walk", 1)
    catalog.fetch("SEOUL-NORTH", "인천", 3.0)
    assert pages == ["1"]
