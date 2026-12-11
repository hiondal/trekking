"""사실 대조 검사(코스 DB 값 ↔ 문장 표현) · 출처 우선순위 · 코스 근거 인용 규칙."""
import pytest

from app.domain import rag_rules, sentence_rules
from app.domain.enums import TemplateReason
from tests.fakes import candidate, chunk

# 쉼터 1곳 · 간격 39분 · 5.0km · 75분 · 오르막 HIGH · 계단 MEDIUM · 화장실 없음
SPARSE = candidate("c-9", shelter_count=1, average_shelter_interval_minutes=39.0, distance_km=5.0,
                   standard_walk_minutes=75, ascent_level="HIGH", stair_level="MEDIUM", facility_names=["능선 벤치"])
# 쉼터 4곳 · 15분 · 3.2km · 90분 · LOW · LOW · 화장실 있음(기본 견본)
DENSE = candidate("c-1")


@pytest.mark.parametrize(("sentence", "code"), [
    ("쉼터가 많아 편하게 걸을 수 있어요", "SHELTER_MANY"),
    ("곳곳에 쉼터가 있어 쉬어 가기 좋아요", "SHELTER_MANY"),
    ("여러 곳 쉼터에서 쉬어 가요", "SHELTER_MANY"),
    ("쉼터 간격이 짧아 무리 없이 걷기 편해요", "SHELTER_INTERVAL_SHORT"),
    ("쉼터 사이가 가까워 자주 쉬어 갈 수 있어요", "SHELTER_INTERVAL_SHORT"),
    ("짧은 쉼터 간격 덕분에 편해요", "SHELTER_INTERVAL_SHORT"),
    ("화장실이 가까이 있어 마음 편해요", "TOILET_ABSENT"),
    ("거리가 짧아 부담 없어요", "DISTANCE_SHORT"),
    ("짧은 길이라 가볍게 다녀와요", "DISTANCE_SHORT"),
    ("금방 다녀올 수 있어 편해요", "WALK_TIME_SHORT"),
    ("완만한 길이라 걷기 편해요", "FLAT_UNSUPPORTED"),
    ("오르막이 거의 없어 편해요", "FLAT_UNSUPPORTED"),
    ("계단이 거의 없어 걷기 편해요", "STAIRS_UNSUPPORTED"),
    ("쉼터 4곳에서 쉬어 가요", "COUNT_MISMATCH"),
    ("4.2km 숲길이라 편해요", "DISTANCE_MISMATCH"),
    ("85분이면 다 걸어요", "MINUTES_MISMATCH"),
    ("2시간이면 다 걸어요", "HOURS_MISMATCH"),
])
def test_fact_violation_samples_are_blocked(sentence, code):
    assert code in [item.code for item in sentence_rules.check_facts(sentence, SPARSE)]


@pytest.mark.parametrize("sentence", [
    "쉼터가 많아 편하게 걸을 수 있어요",
    "쉼터 간격이 짧아 무리 없이 걷기 편해요",
    "쉼터 간격이 짧은 길이라 편해요",  # '짧은 길'을 거리 주장으로 보지 않음
    "화장실이 가까이 있어 마음 편해요",
    "거리가 짧아 부담 없어요",
    "완만한 길이라 걷기 편해요",
    "계단이 거의 없어 걷기 편해요",
    "쉼터 4곳에서 쉬어 가요",
    "3.2km 숲길이라 편해요",
    "90분이면 다 걸어요",
    "15분마다 쉬어 갈 수 있어요",
    "소나무 그늘이 길게 이어져 시원해요",
])
def test_supported_sentences_pass(sentence):
    assert sentence_rules.check_facts(sentence, DENSE) == []


def test_original_defect_one_shelter_called_many():
    one = candidate("c-2", shelter_count=1)
    found = sentence_rules.check_facts("쉼터가 많아 쉬어 가기 좋아요", one)
    assert [item.code for item in found] == ["SHELTER_MANY"] and "쉼터_수가 1" in found[0].feedback


def test_unknown_values_cannot_be_claimed():
    unknown = candidate("c-3", average_shelter_interval_minutes=None, distance_km=None, standard_walk_minutes=None)
    codes = [item.code for item in sentence_rules.check_facts("쉼터 간격이 짧고 거리가 짧아 금방 걸어요", unknown)]
    assert codes == ["SHELTER_INTERVAL_SHORT", "DISTANCE_SHORT", "WALK_TIME_SHORT"]


def test_toilet_negation_contradicts_course_with_toilet():
    assert [item.code for item in sentence_rules.check_facts("화장실이 없어 미리 들러요", DENSE)] == ["TOILET_CONTRADICT"]
    assert sentence_rules.check_facts("화장실이 없어 미리 들러요", SPARSE) == []


def test_zero_shelter_course_cannot_mention_shelter():
    none = candidate("c-4", shelter_count=0, average_shelter_interval_minutes=None)
    assert "SHELTER_ABSENT" in [item.code for item in sentence_rules.check_facts("그늘 쉼터에서 쉬어요", none)]
    assert sentence_rules.check_facts("쉼터가 없어 물을 챙겨요", none) == []


def test_fact_reason_maps_to_existing_template_reasons():
    toilet = sentence_rules.check_facts("화장실이 가까워요", SPARSE)
    shelter = sentence_rules.check_facts("쉼터가 많아요", SPARSE)
    assert sentence_rules.fact_reason(toilet) is TemplateReason.VALIDATION_FACILITY_NAME
    assert sentence_rules.fact_reason(shelter) is TemplateReason.VALIDATION_NUMBER
    assert sentence_rules.fact_reason(toilet + shelter) is TemplateReason.VALIDATION_NUMBER


def test_fact_feedback_has_material_values_but_no_facility_names():
    text = sentence_rules.fact_feedback(sentence_rules.check_facts("쉼터가 많고 화장실이 가까워요", SPARSE))
    assert "쉼터_수가 1" in text and "능선 벤치" not in text and "<material>" in text


def test_prioritize_evidence_puts_course_chunks_first_keeping_rank_order():
    common1, course1, common2, route1 = (chunk("s1", "a", scope_key="common"), chunk("c1", "b"),
                                         chunk("s2", "c", scope_key="common"), chunk("r1", "d", scope_key="route:x"))
    ordered = rag_rules.prioritize_evidence([common1, course1, common2, route1])
    assert [item.chunk_id for item in ordered] == ["c1", "r1", "s1", "s2"]


def test_course_citation_rule():
    evidence = [chunk("s1", "a", scope_key="common"), chunk("c1", "b")]
    failures = rag_rules.verify_course_citation("s1", evidence)
    assert failures and "c1" in failures[0]
    assert rag_rules.verify_course_citation("c1", evidence) == []
    assert rag_rules.verify_course_citation("s1", [chunk("s1", "a", scope_key="common")]) == []
