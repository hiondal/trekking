"""도메인 규칙 시험: 통제 판정 경계(71 · 72 · 73시간), 출발 막음, 기간, 경로 부호화, 쉼터 기한, 날씨 구간, 정렬."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.control_rules import decide_control_status, departure_block_reason, is_source_stale, is_within_periods
from app.domain.entities import ControlSource, GeoPoint
from app.domain.enums import BlockReason, CheckMethod, ControlSourceType, ControlStatus
from app.domain.polyline import decode_polyline, encode_polyline
from app.domain.saved_course_rules import has_control_alert, is_past_date
from app.domain.shelter_rules import add_months, is_overdue, overdue_days, recheck_due_date
from app.domain.weather_rules import latest_forecast_base

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
STALE_HOURS = 72  # 시험용 기준값(운영은 설정 표)


def source(controlled, hours_ago):
    last = None if hours_ago is None else NOW - timedelta(hours=hours_ago)
    return ControlSource(
        ControlSourceType.FOREST_FIRE_RESTRICTION, "산림청", None, None, CheckMethod.AUTO, controlled, last
    )


@pytest.mark.parametrize("hours,stale", [(71, False), (72, False), (73, True)])
def test_source_staleness_boundary(hours, stale):
    assert is_source_stale(source(False, hours), NOW, STALE_HOURS) is stale


def test_never_succeeded_source_is_stale():
    assert is_source_stale(source(None, None), NOW, STALE_HOURS)


@pytest.mark.parametrize(
    "sources,expected",
    [
        ([], ControlStatus.UNVERIFIABLE),
        ([source(False, 1)], ControlStatus.NOT_CONTROLLED),
        ([source(False, 1), source(True, 100)], ControlStatus.CONTROLLED),
        ([source(False, 1), source(None, None)], ControlStatus.UNVERIFIABLE),
        ([source(False, 73)], ControlStatus.UNVERIFIABLE),
    ],
)
def test_control_status(sources, expected):
    assert decide_control_status(sources, NOW, STALE_HOURS) == expected


@pytest.mark.parametrize(
    "sources,expected",
    [
        ([], BlockReason.CONTROL_UNVERIFIABLE),
        ([source(True, 1)], BlockReason.CONTROLLED),
        ([source(None, None)], BlockReason.CONTROL_UNVERIFIABLE),
        ([source(False, 73)], BlockReason.CONTROL_INFO_STALE),
        ([source(False, 72)], None),
    ],
)
def test_departure_block_reason(sources, expected):
    assert departure_block_reason(sources, NOW, STALE_HOURS) == expected


@pytest.mark.parametrize(
    "day,periods,expected",
    [
        (date(2026, 12, 15), [("11-01", "12-15")], True),
        (date(2026, 12, 16), [("11-01", "12-15")], False),
        (date(2027, 1, 10), [("12-01", "02-15")], True),
        (date(2026, 7, 1), [("12-01", "02-15")], False),
    ],
)
def test_within_periods(day, periods, expected):
    assert is_within_periods(day, periods) is expected


def test_polyline_round_trip():
    points = [GeoPoint(37.60123, 127.00456), GeoPoint(37.61, 127.01), GeoPoint(37.62, 126.99)]
    decoded = decode_polyline(encode_polyline(points))
    assert [(round(p.lat, 5), round(p.lng, 5)) for p in decoded] == [(round(p.lat, 5), round(p.lng, 5)) for p in points]


def test_shelter_recheck_dates():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert recheck_due_date(date(2026, 6, 15), 6) == date(2026, 12, 15)
    assert is_overdue(date(2026, 6, 10), date(2026, 12, 11), 6) is True
    assert is_overdue(date(2026, 6, 15), date(2026, 12, 15), 6) is False  # 기한 당일은 아직 유효
    assert is_overdue(None, date(2026, 12, 11), 6) is True
    assert overdue_days(date(2026, 6, 10), date(2026, 12, 12), 6) == 2


def test_saved_course_rules():
    assert is_past_date(date(2026, 12, 10), date(2026, 12, 11)) is True
    assert is_past_date(date(2026, 12, 11), date(2026, 12, 11)) is False
    assert is_past_date(None, date(2026, 12, 11)) is False
    assert has_control_alert(NOW, NOW - timedelta(days=1)) is True
    assert has_control_alert(None, NOW) is False


def test_latest_forecast_base_respects_publish_delay():
    hours = [2, 5, 8, 11, 14, 17, 20, 23]
    before = latest_forecast_base(datetime(2026, 12, 11, 14, 5), hours, 10)  # 14시 발표 직후 자료 미게시
    after = latest_forecast_base(datetime(2026, 12, 11, 14, 11), hours, 10)
    assert before.hour == 11 and after.hour == 14
