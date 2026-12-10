"""나들이 뒤 질문 답 검증 규칙."""


def reason_allowed(held_back: bool | None, held_back_reason: str | None) -> bool:
    """'참았음'이 아닌데 까닭을 보내면 허용하지 않음."""
    return held_back_reason is None or held_back is True
