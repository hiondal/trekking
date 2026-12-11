"""공공데이터 실호출 시험(기상청 · 산림청 · 두루누비). 고정 응답 대체 없이 실제 주소를 부름.

성공하면 응답 모양을 확인하고, 인증키 미승인 · 주소 오류 등으로 실패하면 오류 코드(키 값 제외)를 사유로 건너뜀 표시함.
"""

from datetime import UTC, datetime

import pytest

from app.application.models.common import DependencyUnavailableError
from app.infrastructure.kma_weather_client import KmaWeatherClient
from app.infrastructure.public_data_client import PublicDataClient
from app.infrastructure.public_trail_catalogs import DurunubiTrailCatalog, ForestTrailCatalog
from app.infrastructure.resilience import CircuitBreaker
from app.infrastructure.settings import load_settings
from app.infrastructure.system_clock import SystemClock

REAL_TIMEOUT_SECONDS = 10.0  # 실호출 시험은 정기 작업 제한 시간과 같은 여유를 둠


@pytest.fixture(scope="module")
def settings():
    try:
        s = load_settings()
    except Exception:
        pytest.skip("환경변수 없음")
    if not s.data_go_kr_service_key.get_secret_value():
        pytest.skip("DATA_GO_KR_SERVICE_KEY 없음")
    return s


def client(settings, name):
    return PublicDataClient(settings.data_go_kr_service_key.get_secret_value(), CircuitBreaker(name, 5, 60))


def attempt(action):
    try:
        return action()
    except DependencyUnavailableError as exc:
        pytest.skip(f"실호출 실패(원인 기록): {exc}")


def test_kma_real_forecast_and_warning(settings):
    kma = KmaWeatherClient(
        client(settings, "kma"), settings.kma_base_url, settings.kma_warning_station_id, SystemClock()
    )
    reading = attempt(lambda: kma.fetch("SEOUL-NORTH", 61, 129, REAL_TIMEOUT_SECONDS))
    assert reading.base_time <= datetime.now(UTC)
    assert reading.max_temperature_c is not None or reading.min_temperature_c is not None


def test_forest_real_trail_catalog(settings):
    catalog = ForestTrailCatalog(
        client(settings, "forest"), settings.public_data_base_url, settings.public_data_trail_path
    )
    result = attempt(lambda: catalog.fetch("SEOUL-NORTH", "북한산", REAL_TIMEOUT_SECONDS))
    assert all(item.trail_ref.startswith("forest:") for item in result)


def test_durunubi_real_course_list(settings):
    catalog = DurunubiTrailCatalog(client(settings, "duru"), settings.durunubi_base_url, settings.data_go_kr_mobile_app)
    result = attempt(lambda: catalog.fetch("SEOUL-NORTH", "서울", REAL_TIMEOUT_SECONDS))
    assert all(item.trail_ref.startswith("durunubi:") for item in result)
