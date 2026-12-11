"""일몰 시각 계산 규칙(UFR-WALK 해 질 녘 안내용 묶음 일몰 표).

NOAA(미국 해양대기청) 태양 위치 근사식으로 계산함. 오차 약 1 ~ 2분이며 휴대폰 안내 용도로 충분함.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

# 목적: 해가 지평선 아래로 넘어가는 순간의 태양 고도. 대기 굴절(34분)과 태양 반지름(16분)을 더한 표준값.
SUNSET_ZENITH_DEGREES = 90.833


def sunset_minutes_utc(day: date, lat: float, lng: float) -> float | None:
    """그날 일몰 시각을 UTC 자정부터 분으로 계산함. 백야 · 극야로 일몰이 없으면 None.

    방법: 율리우스 세기 → 태양 적위 · 균시차 → 일몰 시간각 → UTC 분 순으로 계산함.
    """
    jd = day.toordinal() + 1721424.5 + 0.5  # 그날 UTC 정오의 율리우스일
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = (
        math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + math.sin(2 * mr) * (0.019993 - 0.000101 * t)
        + math.sin(3 * mr) * 0.000289
    )
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    mean_obliq = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
    obliq = mean_obliq + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(math.asin(math.sin(math.radians(obliq)) * math.sin(math.radians(app_long))))
    y = math.tan(math.radians(obliq / 2)) ** 2
    l0r = math.radians(l0)
    eq_time = 4 * math.degrees(
        y * math.sin(2 * l0r)
        - 2 * e * math.sin(mr)
        + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
        - 0.5 * y * y * math.sin(4 * l0r)
        - 1.25 * e * e * math.sin(2 * mr)
    )
    lat_r, decl_r = math.radians(lat), math.radians(decl)
    cos_ha = math.cos(math.radians(SUNSET_ZENITH_DEGREES)) / (math.cos(lat_r) * math.cos(decl_r)) - math.tan(
        lat_r
    ) * math.tan(decl_r)
    if cos_ha < -1 or cos_ha > 1:
        return None
    hour_angle = math.degrees(math.acos(cos_ha))
    return 720 - 4 * (lng - hour_angle) - eq_time


def sunset_table(start: date, days: int, lat: float, lng: float, utc_offset_hours: int) -> list[tuple[date, str]]:
    """시작 날짜부터 days일 동안의 지역 시각 일몰 표(날짜, 'HH:MM')를 만듦.

    인자: utc_offset_hours는 설정값(한국 표준시 9). 일몰이 없는 날은 표에서 빠짐.
    """
    table: list[tuple[date, str]] = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        minutes = sunset_minutes_utc(day, lat, lng)
        if minutes is None:
            continue
        local = round(minutes + utc_offset_hours * 60) % (24 * 60)
        table.append((day, f"{local // 60:02d}:{local % 60:02d}"))
    return table
