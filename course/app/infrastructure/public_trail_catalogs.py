"""공공 코스 정보 어댑터: 산림청 등산로정보(EXT-07) · 한국관광공사 두루누비(EXT-09).

공공누리 1유형(제한 없음) 자료만 씀.
"""

from __future__ import annotations

import re

from app.application.models.records import PublicTrailRecord
from app.application.ports import TrailCatalogPort
from app.infrastructure.public_data_client import PublicDataClient, items_of

KOGL_UNRESTRICTED = 1  # 공공누리 1유형: 이용허락범위 제한 없음(원천 검토 S01 · S11)
FOREST_AGENCY, FOREST_DATASET = "산림청", "등산로정보"
DURUNUBI_AGENCY, DURUNUBI_DATASET = "한국관광공사", "두루누비 코스정보"
DURUNUBI_OPERATION = "courseList"
RESULT_ROWS = 100  # 한 번에 받을 항목 수
FOREST_CODE_IN_FILE = re.compile(r"/(\d+)\.zip$")  # 응답에 산 코드 칸이 없어 등산로 파일 이름의 숫자를 코드로 씀


class ForestTrailCatalog(TrailCatalogPort):
    """TrailCatalogPort를 산림청 산 · 등산로 정보 API로 구현함.

    실제 응답 항목은 mntnnm(산 이름) · mntnfile(등산로 파일 주소) · mntninfourl · mntnimg뿐이며 코드 칸은 없음.
    산 코드는 mntnfile 끝의 숫자(예: .../1105040200.zip)에서 읽고, 없으면 산 이름을 씀. 이름 검색은 완전 일치임.
    """

    def __init__(self, client: PublicDataClient, base_url: str, trail_path: str):
        self._client, self._url = client, f"{base_url.rstrip('/')}{trail_path}"

    def fetch(self, region_code: str, query: str, timeout_seconds: float) -> list[PublicTrailRecord]:
        """산 이름 검색어로 공공 코스 정보를 읽음. 예외: 실패하면 DependencyUnavailableError."""
        body = self._client.get(
            self._url, {"mntnNm": query, "numOfRows": RESULT_ROWS, "pageNo": 1, "_type": "json"}, timeout_seconds
        )
        records = []
        for item in items_of(body):
            name = str(item.get("mntnnm") or "").strip()
            if not name:
                continue
            found = FOREST_CODE_IN_FILE.search(str(item.get("mntnfile") or ""))
            records.append(
                PublicTrailRecord(
                    trail_ref=f"forest:{found.group(1) if found else name}",
                    trail_name=name,
                    region_code=region_code,
                    kogl_type=KOGL_UNRESTRICTED,
                    agency_name=FOREST_AGENCY,
                    dataset_name=FOREST_DATASET,
                )
            )
        return records


class DurunubiTrailCatalog(TrailCatalogPort):
    """TrailCatalogPort를 두루누비 코스 목록 API로 구현함. 코스 이름 · 시군구에 검색어가 들어간 항목만 남김."""

    def __init__(self, client: PublicDataClient, base_url: str, mobile_app: str, max_pages: int = 5):
        self._client, self._base_url, self._mobile_app = client, base_url.rstrip("/"), mobile_app
        # 전체 코스가 한 쪽(100건)을 넘으므로 totalCount까지 이어 읽되, 쪽 수 상한은 설정이 정함
        self._max_pages = max_pages

    def fetch(self, region_code: str, query: str, timeout_seconds: float) -> list[PublicTrailRecord]:
        """코스 목록에서 검색어에 맞는 코스를 읽음(전체 건수까지 쪽을 넘겨 읽음).

        예외: 실패하면 DependencyUnavailableError.
        """
        items: list[dict] = []
        for page in range(1, self._max_pages + 1):
            body = self._client.get(
                f"{self._base_url}/{DURUNUBI_OPERATION}",
                {
                    "MobileOS": "ETC",
                    "MobileApp": self._mobile_app,
                    "_type": "json",
                    "numOfRows": RESULT_ROWS,
                    "pageNo": page,
                },
                timeout_seconds,
            )
            page_items = items_of(body)
            items.extend(page_items)
            if not page_items or len(items) >= int(body.get("totalCount") or 0):
                break
        return [
            PublicTrailRecord(
                trail_ref=f"durunubi:{item['crsIdx']}",
                trail_name=str(item["crsKorNm"]),
                region_code=region_code,
                kogl_type=KOGL_UNRESTRICTED,
                agency_name=DURUNUBI_AGENCY,
                dataset_name=DURUNUBI_DATASET,
            )
            for item in items
            if item.get("crsIdx") and item.get("crsKorNm") and query in f"{item['crsKorNm']} {item.get('sigun', '')}"
        ]
