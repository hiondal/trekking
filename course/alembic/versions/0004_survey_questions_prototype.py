"""세 가지 질문(30) 문구를 화면 시안대로 바꿈(I-20). 설정 표 값이 이전 시드 그대로일 때만 바꿔 운영 변경은 보존하고,
바꾼 경우 ConfigChanged 안쪽 사건을 적어 작업자가 설정 묶음 새 판을 발행하게 함.

답 코드는 그대로: ① 첫 보기 = walked_together_to_end true ② 첫 보기 = held_back true(까닭 COULD_NOT_SAY ·
DID_NOT_KNOW_WHERE는 화면 고정 값) ③ 위 보기부터 만족 5 ~ 1점(보기 5개).

Revision ID: 0004
Revises: 0003
"""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SEED_FILE = Path(__file__).resolve().parents[2] / "seed" / "config_entries.json"
KEY = "survey_questions"
PREVIOUS = [
    {"question_id": "q1", "text": "오늘 길은 두 분께 편하셨어요?", "choices": ["편했어요", "보통이에요", "힘들었어요"]},
    {"question_id": "q2", "text": "쉬어 갈 곳은 충분했어요?", "choices": ["충분했어요", "보통이에요", "부족했어요"]},
    {"question_id": "q3", "text": "다음에도 이런 길을 걷고 싶으세요?", "choices": ["네", "잘 모르겠어요", "아니요"]},
]


def _replace(current: list, new: list) -> None:
    """설정 표 값이 current와 같을 때만 new로 바꾸고 설정 묶음 재발행 사건을 적음."""
    bind = op.get_bind()
    row = bind.execute(sa.text("SELECT config_value FROM config_entry WHERE config_key = :k"), {"k": KEY}).first()
    if row is None or json.loads(row[0]) != current:
        return
    bind.execute(
        sa.text("UPDATE config_entry SET config_value = :v WHERE config_key = :k"),
        {"k": KEY, "v": json.dumps(new, ensure_ascii=False)},
    )
    bind.execute(
        sa.text(
            "INSERT INTO outbox (event_id, event_type, schema_version, occurred_at, channel, payload) "
            "VALUES (:id, 'ConfigChanged', 1, :at, 'INNER_EVENT', :p)"
        ),
        {"id": str(uuid.uuid4()), "at": datetime.now(UTC).replace(tzinfo=None), "p": json.dumps({"keys": [KEY]})},
    )


def upgrade() -> None:
    """이전 시드 문구 → 시안 문구."""
    _replace(PREVIOUS, json.loads(SEED_FILE.read_text(encoding="utf-8"))[KEY])


def downgrade() -> None:
    """시안 문구 → 이전 시드 문구."""
    _replace(json.loads(SEED_FILE.read_text(encoding="utf-8"))[KEY], PREVIOUS)
