"""마침 · 나들이 닫힘 규칙."""

from app.domain.entities import MeasuredRecord
from app.domain.walk.entities import FinishOutcome, Participant
from app.domain.walk.enums import FinishType, OutingStatus, ParticipantStatus


def close_outcome(participants: list[Participant]) -> FinishOutcome:
    """모든 참여자가 마침 · 중단이면 나들이를 닫음. 한 분이라도 마쳤으면 ENDED, 아니면 STOPPED."""
    if not participants or not all(p.status.is_closed for p in participants):
        return FinishOutcome(False, OutingStatus.IN_PROGRESS, False)
    finished = [p for p in participants if p.status == ParticipantStatus.FINISHED]
    completed = bool(finished) and all(
        p.status == ParticipantStatus.FINISHED and p.finish_type == FinishType.ARRIVAL for p in participants
    )
    status = OutingStatus.ENDED if finished else OutingStatus.STOPPED
    return FinishOutcome(True, status, completed)


def merge_measured(values: list[MeasuredRecord]) -> MeasuredRecord:
    """두 휴대폰 값 합치기: 거리 · 걸은 시간은 작은 값, 쉼 횟수는 큰 값, 둘 다 없으면 None."""
    distances = [v.distance_meters for v in values if v.distance_meters is not None]
    minutes = [v.walked_minutes for v in values if v.walked_minutes is not None]
    rests = [v.rest_count for v in values if v.rest_count is not None]
    return MeasuredRecord(
        walked_minutes=min(minutes) if minutes else None,
        distance_meters=min(distances) if distances else None,
        rest_count=max(rests) if rests else None,
    )
