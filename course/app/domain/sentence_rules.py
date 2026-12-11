"""이유 문장 규칙(FR-017). 문장 틀은 확인된 수치만 씀(지어낸 값 0건)."""

from __future__ import annotations

from app.domain.entities import ReasonSentence
from app.domain.enums import SentenceType


def template_sentence(shelter_count: int, average_interval_minutes: float | None, max_length: int) -> str:
    """'쉼터 n곳, 쉼터 사이 평균 m분' 문장 틀을 만듦.

    반환값: 평균 간격이 없으면 '쉼터 n곳'만 씀. max_length(설정값 40자)를 넘지 않음.
    """
    if average_interval_minutes is None:
        text = f"쉼터 {shelter_count}곳"
    else:
        text = f"쉼터 {shelter_count}곳, 쉼터 사이 평균 {round(average_interval_minutes)}분"
    return text[:max_length]


def usable_ai_sentence(sentence: ReasonSentence | None, entry_type: SentenceType | None, max_length: int) -> str | None:
    """저장 문장을 그대로 쓸 수 있으면 문장을, 아니면 None(그 카드만 문장 틀)을 돌려줌.

    방법: 문장 사본이 AI 종류 · 문장 있음 · 길이 안이고, 순위 줄 종류가 비교 묶음 틀이 아닐 때만 씀.
    """
    if entry_type == SentenceType.COMPARISON_TEMPLATE:
        return None
    if sentence is None or sentence.sentence_type != SentenceType.AI or not sentence.sentence:
        return None
    if len(sentence.sentence) > max_length:
        return None
    return sentence.sentence
