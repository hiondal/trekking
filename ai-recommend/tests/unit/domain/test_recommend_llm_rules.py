"""순위 · 비교 묶음 · 철회 범위 규칙과 LLM 재시도 · 비용 규칙."""
import pytest

from app.domain import llm_call_rules, recommend_rules
from app.domain.enums import Season, SentenceStatus, SentenceType, WeatherBand


def test_fitness_stage_maps_three_levels_and_rejects_unknown():
    assert [recommend_rules.fitness_stage(level) for level in ("LOW", "MEDIUM", "HIGH")] == [1, 2, 3]
    with pytest.raises(ValueError):
        recommend_rules.fitness_stage("VERY_LOW")


@pytest.mark.parametrize(("received", "stored", "consent", "withdrawn", "expected"), [
    (2, None, 1, None, True),
    (2, 1, 1, None, True),
    (1, 1, 1, None, False),
    (1, 2, 1, None, False),
    (3, 2, 1, 1, False),
    (3, 2, 2, 1, True),
])
def test_should_apply_profile_drops_late_or_pre_withdrawal_events(received, stored, consent, withdrawn, expected):
    assert recommend_rules.should_apply_profile(received, stored, consent, withdrawn) is expected


def test_comparison_group_is_stable_and_follows_ratio():
    ids = [f"ps_{index:04d}" for index in range(2000)]
    first = [recommend_rules.assign_comparison_group(pid, 0.5) for pid in ids]
    assert first == [recommend_rules.assign_comparison_group(pid, 0.5) for pid in ids]
    assert 0.45 < sum(first) / len(first) < 0.55
    assert not any(recommend_rules.assign_comparison_group(pid, 0.0) for pid in ids[:50])
    assert all(recommend_rules.assign_comparison_group(pid, 1.0) for pid in ids[:50])


def test_sentence_type_decision():
    assert recommend_rules.decide_sentence_type(True, SentenceStatus.AI_READY) is SentenceType.COMPARISON_TEMPLATE
    assert recommend_rules.decide_sentence_type(False, SentenceStatus.AI_READY) is SentenceType.AI
    assert recommend_rules.decide_sentence_type(False, SentenceStatus.TEMPLATE_MARKED) is SentenceType.TEMPLATE
    assert recommend_rules.decide_sentence_type(False, SentenceStatus.MISSING) is SentenceType.TEMPLATE


def test_sentence_key_has_no_couple_info_and_checks_stage():
    key = recommend_rules.make_sentence_key("c-1", WeatherBand.HOT, 2, Season.SUMMER)
    assert (key.course_id, key.stage) == ("c-1", 2)
    with pytest.raises(ValueError):
        recommend_rules.make_sentence_key("c-1", WeatherBand.HOT, 0, Season.SUMMER)


@pytest.mark.parametrize(("withdrawal", "scope"), [
    ("WITHDRAWAL", "ALL"), ("DELETION", "ALL"), ("PROCESSING_SUSPENSION", "ALL"),
    ("FITNESS_CONSENT_WITHDRAWAL", "ALL"), ("LOCATION_CONSENT_WITHDRAWAL", "WALK_HISTORY"),
    ("OPTIONAL_CONSENT_WITHDRAWAL", "NONE"),
])
def test_withdrawal_scope_three_way(withdrawal, scope):
    assert recommend_rules.decide_withdrawal_scope(withdrawal) == scope


def test_withdrawal_scope_rejects_unknown():
    with pytest.raises(ValueError):
        recommend_rules.decide_withdrawal_scope("SOMETHING_ELSE")


def test_backoff_uses_retry_after_else_exponential_with_jitter():
    assert llm_call_rules.backoff_seconds(1, 0.5, 0.0, 7.0) == 7.0
    assert llm_call_rules.backoff_seconds(1, 0.5, 0.0, None) == 0.5
    assert llm_call_rules.backoff_seconds(2, 0.5, 0.0, None) == 1.0
    assert llm_call_rules.backoff_seconds(2, 0.5, 1.0, None) == 2.0
    assert llm_call_rules.should_wait(None, 10) and llm_call_rules.should_wait(10, 10)
    assert not llm_call_rules.should_wait(11, 10)


def test_cost_and_alert_threshold_boundaries_79_80_81():
    cost = llm_call_rules.estimate_cost_usd(3000, 300, 0.000075, 0.0003)
    assert cost == pytest.approx(0.000315)
    assert not llm_call_rules.crossed_alert_threshold(0.70, 0.79, 0.8)
    assert llm_call_rules.crossed_alert_threshold(0.79, 0.80, 0.8)
    assert not llm_call_rules.crossed_alert_threshold(0.80, 0.81, 0.8)
    assert llm_call_rules.is_throttled(llm_call_rules.cost_ratio(30, 30))
    assert not llm_call_rules.is_throttled(llm_call_rules.cost_ratio(29.9, 30))
    assert llm_call_rules.cost_ratio(1, 0) == 1.0
