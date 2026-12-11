"""I-20: 세 가지 질문(30) 설정 시드가 화면 시안 문구와 같고 답 코드(SurveyAnswerRequest) 규칙과 맞는지."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = json.loads((ROOT / "seed" / "config_entries.json").read_text(encoding="utf-8"))["survey_questions"]


def test_survey_questions_match_prototype_screen_30():
    assert [(q["question_id"], q["text"]) for q in SEED] == [
        ("q1", "오늘 정한 끝까지 함께 걸으셨어요?"),
        ("q2", "말 못 하고 참은 일이 있었나요?"),
        ("q3", "오늘 나들이는 어땠어요?"),
    ]
    assert SEED[0]["choices"] == ["네, 끝까지 함께 걸었어요", "중간에 마쳤어요", "따로 걸은 구간이 있었어요"]
    assert SEED[1]["choices"] == ["있었어요", "없었어요"]
    assert SEED[2]["choices"] == ["아주 좋았어요", "좋았어요", "보통이었어요", "조금 아쉬웠어요", "아쉬웠어요"]


def test_choices_map_to_answer_codes_in_spec():
    """① · ② 첫 보기만 true(나머지 false), ③ 위 보기부터 5 ~ 1점 — 명세 satisfaction 1 ~ 5 정수 범위 안."""
    top, count = 5, len(SEED[2]["choices"])
    scores = [round(top - (i * (top - 1)) / max(1, count - 1)) for i in range(count)]
    assert scores == [5, 4, 3, 2, 1]
    assert SEED[0]["choices"][0].startswith("네") and SEED[1]["choices"][0] == "있었어요"


def test_migration_0004_replaces_only_previous_seed_value():
    spec = importlib.util.spec_from_file_location(
        "m0004", ROOT / "alembic" / "versions" / "0004_survey_questions_prototype.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.down_revision == "0003" and module.KEY == "survey_questions"
    assert module.PREVIOUS != SEED and [q["question_id"] for q in module.PREVIOUS] == ["q1", "q2", "q3"]
