"""공공데이터 실호출 시험(기상청 · 산림청 · 두루누비). 고정 응답 대체 없이 실제 주소를 부름.

성공하면 응답 모양을 확인하고, 인증키 없음 · 미승인(예: 기상특보 활용신청 전)으로 실패하면
오류 코드(키 값 제외)를 사유로 건너뜀 표시함.
"""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from dotenv import dotenv_values

from app.application.models.common import DependencyUnavailableError
from app.infrastructure.kma_weather_client import KmaWeatherClient
from app.infrastructure.public_data_client import PublicDataClient
from app.infrastructure.public_trail_catalogs import DurunubiTrailCatalog, ForestTrailCatalog
from app.infrastructure.resilience import CircuitBreaker
from app.infrastructure.settings import Settings
from app.infrastructure.system_clock import SystemClock

REAL_TIMEOUT_SECONDS = 10.0  # 실호출 시험은 정기 작업 제한 시간과 같은 여유를 둠


ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Defaults:
    """서비스 설정의 기본 주소 · 값(서비스 전체 설정 없이도 실호출 시험이 돌도록 기본값만 읽음)."""

    def __init__(self, key: str, mobile_app: str):
        self.key, self.data_go_kr_mobile_app = key, mobile_app
        for name in ("kma_base_url", "kma_warning_station_id", "public_data_base_url", "public_data_trail_path"):
            setattr(self, name, Settings.model_fields[name].default)
        self.durunubi_base_url = Settings.model_fields["durunubi_base_url"].default


@pytest.fixture(scope="module")
def settings():
    values = {**dotenv_values(ROOT_ENV), **os.environ}
    key = values.get("DATA_GO_KR_SERVICE_KEY") or ""
    if not key:
        pytest.skip("DATA_GO_KR_SERVICE_KEY 없음")
    return Defaults(key, values.get("DATA_GO_KR_MOBILE_APP") or Settings.model_fields["data_go_kr_mobile_app"].default)


def client(settings, name):
    return PublicDataClient(settings.key, CircuitBreaker(name, 5, 60))


def attempt(action):
    try:
        return action()
    except DependencyUnavailableError as exc:
        pytest.skip(f"실호출 실패(원인 기록): {exc}")


def test_kma_real_forecast_and_warning(settings):
    kma = KmaWeatherClient(
        client(settings, "kma"), settings.kma_base_url, settings.kma_warning_station_id, SystemClock()
    )
    reading = attempt(lambda: kma.fetch("SEOUL-NORTH", 60, 127, REAL_TIMEOUT_SECONDS))
    assert reading.base_time <= datetime.now(UTC)
    assert reading.max_temperature_c is not None or reading.min_temperature_c is not None


def test_forest_real_trail_catalog(settings):
    catalog = ForestTrailCatalog(
        client(settings, "forest"), settings.public_data_base_url, settings.public_data_trail_path
    )
    result = attempt(lambda: catalog.fetch("SEOUL-SOUTH", "관악산", REAL_TIMEOUT_SECONDS))  # 이름 완전 일치 검색
    assert result and result[0].trail_ref.startswith("forest:") and result[0].trail_name == "관악산"


def test_durunubi_real_course_list(settings):
    catalog = DurunubiTrailCatalog(client(settings, "duru"), settings.durunubi_base_url, settings.data_go_kr_mobile_app)
    result = attempt(lambda: catalog.fetch("SEOUL-NORTH", "서울", REAL_TIMEOUT_SECONDS))  # 서울 코스는 2쪽에 있음
    assert result and all(item.trail_ref.startswith("durunubi:") for item in result)
