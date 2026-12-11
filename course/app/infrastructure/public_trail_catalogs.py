"""공공 코스 정보 어댑터: 산림청 등산로정보(EXT-07) · 한국관광공사 두루누비(EXT-09).

공공누리 1유형(제한 없음) 자료만 씀.
"""

from __future__ import annotations

from app.application.models.records import PublicTrailRecord
from app.application.ports import TrailCatalogPort
from app.infrastructure.public_data_client import PublicDataClient, items_of

KOGL_UNRESTRICTED = 1  # 공공누리 1유형: 이용허락범위 제한 없음(원천 검토 S01 · S11)
FOREST_AGENCY, FOREST_DATASET = "산림청", "등산로정보"
DURUNUBI_AGENCY, DURUNUBI_DATASET = "한국관광공사", "두루누비 코스정보"
DURUNUBI_OPERATION = "courseList"
RESULT_ROWS = 100  # 한 번에 받을 항목 수


class ForestTrailCatalog(TrailCatalogPort):
    """TrailCatalogPort를 산림청 산 · 등산로 정보 API로 구현함.

    응답 항목 이름은 mntnid(코드) · mntnnm(이름)을 가정함.
    """

    def __init__(self, client: PublicDataClient, base_url: str, trail_path: str):
        self._client, self._url = client, f"{base_url.rstrip('/')}{trail_path}"

    def fetch(self, region_code: str, query: str, timeout_seconds: float) -> list[PublicTrailRecord]:
        """산 이름 검색어로 공공 코스 정보를 읽음. 예외: 실패하면 DependencyUnavailableError."""
        body = self._client.get(
            self._url, {"mntnNm": query, "numOfRows": RESULT_ROWS, "pageNo": 1, "_type": "json"}, timeout_seconds
        )
        return [
            PublicTrailRecord(
                trail_ref=f"forest:{item['mntnid']}",
                trail_name=str(item["mntnnm"]),
                region_code=region_code,
                kogl_type=KOGL_UNRESTRICTED,
                agency_name=FOREST_AGENCY,
                dataset_name=FOREST_DATASET,
            )
            for item in items_of(body)
            if item.get("mntnid") and item.get("mntnnm")
        ]


class DurunubiTrailCatalog(TrailCatalogPort):
    """TrailCatalogPort를 두루누비 코스 목록 API로 구현함. 코스 이름 · 시군구에 검색어가 들어간 항목만 남김."""

    def __init__(self, client: PublicDataClient, base_url: str, mobile_app: str):
        self._client, self._base_url, self._mobile_app = client, base_url.rstrip("/"), mobile_app

    def fetch(self, region_code: str, query: str, timeout_seconds: float) -> list[PublicTrailRecord]:
        """코스 목록에서 검색어에 맞는 코스를 읽음. 예외: 실패하면 DependencyUnavailableError."""
        body = self._client.get(
            f"{self._base_url}/{DURUNUBI_OPERATION}",
            {"MobileOS": "ETC", "MobileApp": self._mobile_app, "_type": "json", "numOfRows": RESULT_ROWS, "pageNo": 1},
            timeout_seconds,
        )
        return [
            PublicTrailRecord(
                trail_ref=f"durunubi:{item['crsIdx']}",
                trail_name=str(item["crsKorNm"]),
                region_code=region_code,
                kogl_type=KOGL_UNRESTRICTED,
                agency_name=DURUNUBI_AGENCY,
                dataset_name=DURUNUBI_DATASET,
            )
            for item in items_of(body)
            if item.get("crsIdx") and item.get("crsKorNm") and query in f"{item['crsKorNm']} {item.get('sigun', '')}"
        ]
