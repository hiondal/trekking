"""경로 파일(GPX) 해석 어댑터(gpxpy)."""

from __future__ import annotations

import gpxpy
from gpxpy.gpx import GPXException, GPXRoutePoint, GPXTrackPoint

from app.application.models.common import GpxInvalidError
from app.application.models.records import ParsedGpx
from app.application.ports import GpxParserPort
from app.domain.entities import GeoPoint

METERS_PER_KM = 1000.0
MIN_POINTS = 2  # 경로로 볼 수 있는 최소 점 수


class GpxpyParser(GpxParserPort):
    """GpxParserPort를 gpxpy로 구현함."""

    def parse(self, data: bytes) -> ParsedGpx:
        """경로 점 목록 · 거리(km) · 오르막(m, 고도 기록이 있을 때만)을 돌려줌.

        예외: XML이 아니거나 GPX 모양이 아니거나 경로 점이 2개 미만이면 GpxInvalidError.
        """
        try:
            gpx = gpxpy.parse(data)
        except (GPXException, ValueError, UnicodeDecodeError) as exc:
            raise GpxInvalidError(f"GPX 해석 실패: {type(exc).__name__}") from exc
        points: list[GPXTrackPoint | GPXRoutePoint] = [
            p for track in gpx.tracks for seg in track.segments for p in seg.points
        ]
        if not points:
            points = [p for route in gpx.routes for p in route.points]
        if len(points) < MIN_POINTS:
            raise GpxInvalidError("경로 점이 2개 미만")
        length_m = gpx.length_2d() if gpx.tracks else sum(r.length() for r in gpx.routes)
        has_elevation = all(p.elevation is not None for p in points)
        uphill = gpx.get_uphill_downhill().uphill if has_elevation and gpx.tracks else None
        return ParsedGpx(
            points=[GeoPoint(p.latitude, p.longitude) for p in points],
            distance_km=length_m / METERS_PER_KM,
            uphill_m=uphill,
        )
