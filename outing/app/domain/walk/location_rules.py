"""위치 점 저장 여부 규칙."""

from datetime import datetime

from app.domain.walk.entities import IncomingLocationPoint, Participant, PauseWindow


def collectable(
    point: IncomingLocationPoint,
    participant: Participant,
    started_at: datetime | None,
    pauses: list[PauseWindow],
) -> bool:
    """시작 전 · 멈춤 구간 · 수집 멈춤 · 마침 · 동의 철회 뒤 점은 저장하지 않음."""
    if started_at is None or point.recorded_at < started_at:
        return False
    for limit in (participant.collection_stopped_at, participant.finished_at, participant.consent_withdrawn_at):
        if limit is not None and point.recorded_at >= limit:
            return False
    return not any(window.covers(point.recorded_at) for window in pauses)


def excluded_from_judgement(accuracy_meters: float, accuracy_limit_meters: int) -> bool:
    """정확도가 기준보다 나쁘면 판정에서 뺌."""
    return accuracy_meters > accuracy_limit_meters
