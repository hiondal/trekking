"""통제 정보 자동 출처 어댑터: 산림청 산불 입산통제(EXT-07) · 국립공원 탐방로 통제(EXT-08, 기본 꺼짐).

공식 오픈API 응답 형식이 확인되지 않아(설계 X-2) 응답은 items[].code(통제 구역 코드) 목록으로 가정함.
주소를 설정하지 않으면 꺼진 상태로 두고 운영자 수기 확인(통제 정보 관리 화면)만 씀.
"""

from __future__ import annotations

import httpx

from app.application.models.common import DependencyUnavailableError
from app.application.models.records import SourceFetch
from app.application.ports import ClockPort, ControlFeedPort
from app.domain.enums import ControlSourceType
from app.infrastructure.public_data_client import PublicDataClient, items_of
from app.infrastructure.public_trail_catalogs import FOREST_AGENCY, KOGL_UNRESTRICTED
from app.infrastructure.resilience import CircuitBreaker

CODE_FIELD = "code"  # 통제 구역 · 탐방로 코드를 담은 응답 칸(가정)
NATIONAL_PARK_AGENCY, NATIONAL_PARK_DATASET = "국립공원공단", "탐방로 통제 공지"
FOREST_FIRE_DATASET = "산불 입산통제"


class ForestFireControlFeed(ControlFeedPort):
    """ControlFeedPort를 산림청 입산통제 API로 구현함. 요청 주소를 설정해야 켜짐."""

    def __init__(self, client: PublicDataClient, url: str, clock: ClockPort):
        self._client, self._url, self._clock = client, url, clock

    def source_type(self) -> ControlSourceType:
        """이 출처의 종류."""
        return ControlSourceType.FOREST_FIRE_RESTRICTION

    def is_enabled(self) -> bool:
        """요청 주소가 설정돼 있으면 켜짐."""
        return bool(self._url)

    def fetch(self, source_refs: list[str], timeout_seconds: float) -> SourceFetch:
        """통제 중인 구역 코드 가운데 우리 코스의 출처 코드와 겹치는 것만 돌려줌.

        예외: 실패하면 DependencyUnavailableError.
        """
        body = self._client.get(self._url, {"numOfRows": 1000, "pageNo": 1, "_type": "json"}, timeout_seconds)
        wanted = set(source_refs)
        controlled = sorted({str(i[CODE_FIELD]) for i in items_of(body) if i.get(CODE_FIELD)} & wanted)
        return SourceFetch(
            self.source_type(), FOREST_AGENCY, KOGL_UNRESTRICTED, FOREST_FIRE_DATASET, controlled, self._clock.now()
        )


class NationalParkControlFeed(ControlFeedPort):
    """ControlFeedPort를 국립공원 탐방로 통제 공지로 구현함.

    켜기 설정과 주소가 모두 있어야 켜짐(이용 조건 확인 뒤에만).
    """

    def __init__(
        self,
        base_url: str,
        enabled: bool,
        breaker: CircuitBreaker,
        clock: ClockPort,
        client: httpx.Client | None = None,
    ):
        self._url, self._enabled, self._clock = base_url, enabled, clock
        self._breaker = breaker
        self._client = client or httpx.Client()

    def source_type(self) -> ControlSourceType:
        """이 출처의 종류."""
        return ControlSourceType.NATIONAL_PARK_TRAIL

    def is_enabled(self) -> bool:
        """켜기 설정이 true이고 주소가 있을 때만 켜짐(기본 꺼짐, 수기 확인)."""
        return self._enabled and bool(self._url)

    def fetch(self, source_refs: list[str], timeout_seconds: float) -> SourceFetch:
        """공지 주소에서 통제 중인 탐방로 코드를 읽음. 예외: 실패하면 DependencyUnavailableError."""

        def request() -> list[dict]:
            try:
                response = self._client.get(self._url, timeout=timeout_seconds)
                response.raise_for_status()
                return list(response.json().get("items", []))
            except (httpx.HTTPError, ValueError, AttributeError) as exc:
                raise DependencyUnavailableError(f"국립공원 공지 읽기 실패({type(exc).__name__})") from None

        items = self._breaker.call(request)
        wanted = set(source_refs)
        controlled = sorted({str(i[CODE_FIELD]) for i in items if i.get(CODE_FIELD)} & wanted)
        return SourceFetch(
            self.source_type(),
            NATIONAL_PARK_AGENCY,
            KOGL_UNRESTRICTED,
            NATIONAL_PARK_DATASET,
            controlled,
            self._clock.now(),
        )
