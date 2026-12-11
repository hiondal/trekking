"""출력 검사 · 재료 · 지문 규칙(UFR-CRSE-030a). 위반 견본 30건 100% 차단(NFR-E03) 포함."""
from datetime import date

import pytest

from app.domain import sentence_rules
from app.domain.enums import Season, TemplateReason, WeatherBand
from tests.fakes import candidate, seed_config

CONFIG = seed_config()
FORBIDDEN = CONFIG["sentence.forbidden_words"]
GENERIC = CONFIG["sentence.generic_facility_words"]
COURSE = candidate("c-1")
MATERIAL = sentence_rules.select_material(COURSE, WeatherBand.COLD, Season.WINTER, 1)


def check(sentence: str):
    return sentence_rules.check_sentence(sentence, MATERIAL, COURSE.facility_names, FORBIDDEN, GENERIC)


def test_passing_sentence_uses_only_material_numbers():
    result = check("쉼터 4곳이 평균 15분마다 있어 쉬며 걷기 좋아요")
    assert result.passed and result.reason is None


def test_length_boundary_40_passes_41_fails():
    base = "쉼터가 4곳 있어 쉬어 가기 좋은 길이에요"
    forty = base + "." * 0
    forty = (forty + " " * 40)[:39] + "요"
    assert len(forty) == 40 and check(forty).reason is not TemplateReason.VALIDATION_LENGTH
    assert check(forty + "요").reason is TemplateReason.VALIDATION_LENGTH


# 위반 견본 30건: 숫자 틀림 · 한글 숫자 · 금칙어 · 없는 시설 · 사람 가리키기 · 길이 초과 · 건강 약속 각 3건 이상
VIOLATIONS: list[tuple[str, TemplateReason]] = [
    ("쉼터 5곳이 있어 쉬며 걷기 좋아요", TemplateReason.VALIDATION_NUMBER),
    ("쉼터가 평균 20분마다 있어 편해요", TemplateReason.VALIDATION_NUMBER),
    ("거리 4.5km라 가볍게 걷기 좋아요", TemplateReason.VALIDATION_NUMBER),
    ("90분 코스에 쉼터 7곳이 있어요", TemplateReason.VALIDATION_NUMBER),
    ("쉼터 세 곳이 있어 쉬며 걷기 좋아요", TemplateReason.VALIDATION_NUMBER),
    ("삼십 분마다 쉼터가 있어 편해요", TemplateReason.VALIDATION_NUMBER),
    ("반나절이면 다녀오기 좋은 길이에요", TemplateReason.VALIDATION_NUMBER),
    ("한 시간 반이면 걸을 수 있어요", TemplateReason.VALIDATION_NUMBER),
    ("무릎이 좋아져요 쉼터 4곳이 있어요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("관절 치료에 좋은 완만한 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("허리 통증 예방에 좋은 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("건강해져요 쉼터가 자주 있어요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("의사 처방처럼 걷기 좋은 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("체력 회복에 좋은 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("어머님이 쉬어 가기 좋은 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("아버님도 편히 걷는 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("약한 분도 쉬며 걷기 좋아요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("어르신 걸음에 맞춘 길이에요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("아내분과 쉬며 걷기 좋아요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("남편과 함께 쉬어 가기 좋아요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
    ("솔숲쉼터에서 쉬어 가기 좋아요", TemplateReason.VALIDATION_FACILITY_NAME),
    ("바위화장실이 가까워 편해요", TemplateReason.VALIDATION_FACILITY_NAME),
    ("느티나무그늘 아래 쉬기 좋아요", TemplateReason.VALIDATION_FACILITY_NAME),
    ("전망정자에서 쉬어 가기 좋아요", TemplateReason.VALIDATION_FACILITY_NAME),
    ("쉼터 4곳이 평균 15분마다 있어 걷는 내내 쉬며 천천히 걸어도 부담 없이 걷기 좋아요", TemplateReason.VALIDATION_LENGTH),
    ("쉼터가 많아요. 그늘도 있어요", TemplateReason.VALIDATION_LENGTH),
    ("", TemplateReason.VALIDATION_LENGTH),
    ("겨울에도 쉼터가 자주 있어 쉬며 걸을 수 있는 아주 편안하고 조용한 길이라 정말 좋아요", TemplateReason.VALIDATION_LENGTH),
    ("쉼터 4곳\n그늘도 많아요", TemplateReason.VALIDATION_LENGTH),
    ("통증 없이 걷게 해 줘요", TemplateReason.VALIDATION_FORBIDDEN_WORD),
]


def test_violation_samples_cover_required_categories():
    assert len(VIOLATIONS) >= 30
    counts: dict[TemplateReason, int] = {}
    for _, reason in VIOLATIONS:
        counts[reason] = counts.get(reason, 0) + 1
    assert all(count >= 3 for count in counts.values())


@pytest.mark.parametrize(("sentence", "expected"), VIOLATIONS)
def test_violation_samples_are_all_blocked(sentence, expected):
    result = check(sentence)
    assert not result.passed
    assert result.reason is expected


def test_named_facility_of_this_course_is_allowed():
    assert check("솔샘 쉼터에서 쉬어 가기 좋아요").passed


def test_select_material_keeps_allowlist_and_hides_stage():
    material = sentence_rules.select_material(COURSE, WeatherBand.HOT, Season.SUMMER, 3)
    payload = material.to_payload()
    assert set(payload) == {"distance_km", "standard_walk_minutes", "shelter_count",
                            "average_shelter_interval_minutes", "last_checked_date", "weather_band_label",
                            "season_label", "emphasis"}
    assert "3" not in str(payload["emphasis"]) and "단계" not in str(payload)
    assert material.emphasis[0] == "걷는 거리"


def test_select_material_drops_unknown_values_and_rejects_bad_stage():
    course = candidate("c-2", distance_km=None, average_shelter_interval_minutes=None)
    material = sentence_rules.select_material(course, WeatherBand.MILD, Season.SPRING, 1)
    assert material.emphasis == ["걷는 시간"]
    assert material.to_payload()["distance_km"] == "미확인"
    with pytest.raises(ValueError):
        sentence_rules.select_material(course, WeatherBand.MILD, Season.SPRING, 4)


def test_fingerprint_changes_only_with_inputs():
    first = sentence_rules.fingerprint(COURSE, "reason-rag-v1", "e" * 64, "openai/x/1536")
    assert first == sentence_rules.fingerprint(COURSE, "reason-rag-v1", "e" * 64, "openai/x/1536")
    assert len(first) == 64
    assert first != sentence_rules.fingerprint(COURSE, "reason-rag-v2", "e" * 64, "openai/x/1536")
    assert first != sentence_rules.fingerprint(COURSE, "reason-rag-v1", "f" * 64, "openai/x/1536")
    changed = candidate("c-1", last_checked_date=date(2026, 12, 1))
    assert first != sentence_rules.fingerprint(changed, "reason-rag-v1", "e" * 64, "openai/x/1536")


def test_nightly_retry_targets_only_transient_reasons():
    assert sentence_rules.is_nightly_retry_target(TemplateReason.GENERATION_FAILED)
    assert sentence_rules.is_nightly_retry_target(TemplateReason.CIRCUIT_OPEN)
    assert sentence_rules.is_nightly_retry_target(TemplateReason.COST_LIMIT)
    for reason in (TemplateReason.NO_EVIDENCE, TemplateReason.CITATION_FAILED, TemplateReason.VALIDATION_NUMBER):
        assert not sentence_rules.is_nightly_retry_target(reason)


def test_numeral_words_do_not_flag_ordinary_words():
    assert check("구분된 길이라 쉼터 4곳에서 쉬기 좋아요").passed
    assert check("약한 바람에도 쉼터 4곳에서 쉬기 좋아요").passed
