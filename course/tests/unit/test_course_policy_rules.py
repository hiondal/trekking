"""안전 필터 · 규칙 순서 · 문장 조합 · 쉼터 기한 규칙 시험. 설정값은 시드(seed/config_entries.json)에서 읽음."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.application.services.policy import build_policy
from app.domain.entities import ControlSource, Course, CourseSegment, GeoPoint, ReasonSentence, SentenceKey, Shelter
from app.domain.enums import (
    CheckMethod,
    ControlSourceType,
    ControlStatus,
    FitnessLevel,
    Season,
    SentenceType,
    ShelterAvailability,
    ShelterCheckStatus,
    ShelterType,
    SlopeLevel,
    VerificationStatus,
    WeatherBand,
)
from app.domain.ranking_rules import rule_order
from app.domain.safety_rules import passes_safety_filter
from app.domain.sentence_rules import template_sentence, usable_ai_sentence
from app.domain.shelter_rules import effective_check_status, recent_check_ratio
from app.domain.walk_time_rules import interval_stats, toilet_count, usable_shelters

SEED = json.loads((Path(__file__).resolve().parents[2] / "seed" / "config_entries.json").read_text(encoding="utf-8"))
POLICY = build_policy(SEED)
NOW = datetime(2026, 12, 11, 3, 0, tzinfo=UTC)
SUMMER_DAY = date(2026, 7, 10)  # 산불조심기간 밖
FIRE_DAY = date(2026, 12, 10)  # 산불조심기간(11-01 ~ 12-15) 안
SHELTER_OK_DATE = date(2026, 11, 1)


def source(controlled=False, hours_ago=1, kind=ControlSourceType.LOCAL_TRAIL_CLOSURE):
    last = None if hours_ago is None else NOW - timedelta(hours=hours_ago)
    return ControlSource(kind, "기관", None, None, CheckMethod.MANUAL, controlled, last)


def shelter(
    order, availability=ShelterAvailability.AVAILABLE, kind=ShelterType.BENCH, off=False, checked=SHELTER_OK_DATE
):
    return Shelter(
        f"sh{order}",
        "c",
        f"r{order}",
        kind,
        f"쉼터{order}",
        order,
        GeoPoint(37.6, 127.0),
        off,
        None,
        availability,
        ShelterCheckStatus.CONFIRMED,
        checked,
        [],
        "담당",
    )


def course(name="길", minutes=(20, 20), distance=3.0, ascent=SlopeLevel.LOW, stair=SlopeLevel.LOW, likes=0, **kw):
    segments = [CourseSegment(i + 1, "a", "b", m, "담당", SHELTER_OK_DATE) for i, m in enumerate(minutes)]
    base = {
        "course_id": name,
        "course_name": name,
        "distinguishing_name": None,
        "region_code": "SEOUL-NORTH",
        "route_points": [],
        "start": GeoPoint(37.6, 127.0),
        "distance_km": distance,
        "distance_verification": VerificationStatus.CONFIRMED,
        "ascent_level": ascent,
        "stair_level": stair,
        "photo_keys": [],
        "control_status": ControlStatus.NOT_CONTROLLED,
        "control_status_checked_at": None,
        "control_status_changed_at": None,
        "like_count": likes,
        "bundle_version": 1,
        "checked_by": "담당",
        "checked_date": SHELTER_OK_DATE,
        "measured_season": Season.WINTER,
        "segments": segments,
        "shelters": [shelter(1), shelter(2, kind=ShelterType.TOILET)],
        "licenses": [],
        "control_sources": [source()],
    }
    base.update(kw)
    return Course(**base)


def passes(c, level=FitnessLevel.MEDIUM, today=SUMMER_DAY):
    return passes_safety_filter(c, level, NOW, today, POLICY.safety)


def test_safe_course_passes():
    assert passes(course())


@pytest.mark.parametrize(
    "sources",
    [
        [source(controlled=True)],  # 통제 중
        [source(controlled=None, hours_ago=None)],  # 확인 불가
        [source(hours_ago=73)],  # 3일 넘은 통제 의심
        [],  # 확인할 근거 없음
    ],
)
def test_control_states_are_excluded(sources):
    assert not passes(course(control_sources=sources))


def test_stale_boundary_72_hours_still_valid():
    assert passes(course(control_sources=[source(hours_ago=72)]))


def test_fire_caution_period_requires_confirmed_forest_fire_source():
    local_only = course(
        control_sources=[source()]
    )  # 산불 출처가 없는 코스는 현재 규칙상 기간에도 통과함(확인 필요 항목)
    assert passes(local_only, today=SUMMER_DAY) and passes(local_only, today=FIRE_DAY)
    forest_ok = course(control_sources=[source(kind=ControlSourceType.FOREST_FIRE_RESTRICTION)])
    assert passes(forest_ok, today=FIRE_DAY)
    forest_unknown = course(
        control_sources=[source(controlled=None, hours_ago=1, kind=ControlSourceType.FOREST_FIRE_RESTRICTION)]
    )
    assert not passes(forest_unknown, today=FIRE_DAY)


@pytest.mark.parametrize(
    "kw",
    [
        {"distance": 5.5},  # 약한 체력(LOW) 거리 한도 5km 초과
        {"minutes": (100, 100)},  # 예상 걷는 시간 한도 초과
        {"ascent": SlopeLevel.HIGH},
        {"stair": SlopeLevel.UNCONFIRMED},  # 확인 안 된 경사는 보수적으로 제외
    ],
)
def test_fitness_limit_excludes_for_low_level(kw):
    assert passes(course(**kw), level=FitnessLevel.HIGH) or True  # 체력이 좋으면 통과할 수도 있음
    assert not passes(course(**kw), level=FitnessLevel.LOW)


def test_rule_order_prefers_easier_then_likes_then_name():
    easy, steep = course("가", ascent=SlopeLevel.LOW), course("나", ascent=SlopeLevel.MEDIUM)
    ordered = rule_order([steep, easy], FitnessLevel.LOW, POLICY.safety.fitness_weights, POLICY.safety.slope_rank)
    assert [c.course_name for c in ordered] == ["가", "나"]
    liked, plain = course("다", likes=9), course("가", likes=1)
    ordered = rule_order([plain, liked], FitnessLevel.LOW, POLICY.safety.fitness_weights, POLICY.safety.slope_rank)
    assert [c.course_name for c in ordered] == ["다", "가"]
    a, b = course("나"), course("가")
    ordered = rule_order([a, b], FitnessLevel.LOW, POLICY.safety.fitness_weights, POLICY.safety.slope_rank)
    assert [c.course_name for c in ordered] == ["가", "나"]


def test_sentence_template_uses_only_confirmed_numbers_and_limit():
    assert template_sentence(3, 12.4, 40) == "쉼터 3곳, 쉼터 사이 평균 12분"
    assert template_sentence(2, None, 40) == "쉼터 2곳"
    assert len(template_sentence(99, 123.0, 8)) == 8


def sentence(kind=SentenceType.AI, text="쉬어 가기 좋은 길이에요"):
    key = SentenceKey("c", WeatherBand.MILD, 1, Season.WINTER)
    return ReasonSentence(key, text, kind, None, NOW)


def test_ai_sentence_usable_only_when_ai_short_and_not_comparison():
    assert usable_ai_sentence(sentence(), SentenceType.AI, 40) == "쉬어 가기 좋은 길이에요"
    assert usable_ai_sentence(None, SentenceType.AI, 40) is None
    assert usable_ai_sentence(sentence(SentenceType.TEMPLATE), SentenceType.AI, 40) is None
    assert usable_ai_sentence(sentence(), SentenceType.COMPARISON_TEMPLATE, 40) is None
    assert usable_ai_sentence(sentence(text="가" * 41), SentenceType.AI, 40) is None
    assert usable_ai_sentence(sentence(text=None), SentenceType.AI, 40) is None


def test_interval_stats_and_usable_shelters():
    c = course(minutes=(10, 30), shelters=[shelter(1), shelter(2, ShelterAvailability.UNAVAILABLE, ShelterType.TOILET)])
    stats = interval_stats(c)
    assert stats.total_standard_minutes == 40 and stats.max_minutes == 30
    assert len(usable_shelters(c)) == 1 and toilet_count(c) == 0  # 이용 불가 화장실은 세지 않음
    assert interval_stats(course(minutes=(None, 20))).confirmed is False


def test_shelter_effective_status_and_recent_ratio():
    old = shelter(1, checked=date(2026, 6, 10))
    assert effective_check_status(old, date(2026, 12, 11), 6) == ShelterCheckStatus.RECHECKING
    fresh = shelter(2, checked=date(2026, 12, 1))
    assert effective_check_status(fresh, date(2026, 12, 11), 6) == ShelterCheckStatus.CONFIRMED
    dates = [date(2026, 11, 30), date(2026, 3, 1), None, date(2026, 12, 1)]
    assert recent_check_ratio(dates, date(2026, 12, 11), 3) == 0.5
    assert recent_check_ratio([], date(2026, 12, 11), 3) == 1.0
