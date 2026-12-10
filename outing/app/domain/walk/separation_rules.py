"""떨어짐 보정 위치 전달 규칙."""

import math
from datetime import datetime, timedelta

from app.domain.walk.entities import CorrectionDecision, StoredLocationPoint

EARTH_RADIUS_METERS = 6_371_000.0


def distance_meters(a_lat: float, a_lng: float, b_lat: float, b_lng: float) -> float:
    """두 좌표 사이 거리(m, 하버사인)."""
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    d_lat = p2 - p1
    d_lng = math.radians(b_lng - a_lng)
    h = math.sin(d_lat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lng / 2) ** 2
    return 2 * EARTH_RADIUS_METERS * math.asin(math.sqrt(h))


def decide_correction(
    pacesetter_point: StoredLocationPoint | None,
    partner_point: StoredLocationPoint | None,
    *,
    now: datetime,
    last_correction_at: datetime | None,
    threshold_meters: int,
    interval_seconds: int,
    max_point_age_seconds: int,
) -> CorrectionDecision:
    """기준 거리 초과 · 전달 주기 경과 · 점 신선도를 모두 만족할 때만 보정 전달."""
    if pacesetter_point is None or partner_point is None:
        return CorrectionDecision(False, None, "NO_POINT")
    oldest = min(pacesetter_point.recorded_at, partner_point.recorded_at)
    if now - oldest > timedelta(seconds=max_point_age_seconds):
        return CorrectionDecision(False, None, "STALE_POINT")
    gap = distance_meters(pacesetter_point.lat, pacesetter_point.lng, partner_point.lat, partner_point.lng)
    if gap <= threshold_meters:
        return CorrectionDecision(False, gap, "WITHIN_THRESHOLD")
    if last_correction_at is not None and now - last_correction_at < timedelta(seconds=interval_seconds):
        return CorrectionDecision(False, gap, "WITHIN_INTERVAL")
    return CorrectionDecision(True, gap, "SEPARATED")
