"""포인트 적립 규칙."""

from app.domain.cheerpoint.entities import PointDecision
from app.domain.cheerpoint.enums import PointReason


def decide_points(earned_in_outing: int, base_points: int, outing_cap: int) -> PointDecision:
    """나들이 한도 안이면 기본 점수, 한도를 넘는 몫은 0점."""
    if earned_in_outing + base_points <= outing_cap:
        return PointDecision(base_points, False)
    return PointDecision(0, True)


def unique_key(outing_id: str, reason: PointReason, rest_id: str | None = None) -> str:
    """중복 적립 막는 키: (나들이, 사유) 또는 (나들이, 쉼 번호)."""
    if reason == PointReason.CHILD_CHEER and rest_id is not None:
        return f"{outing_id}:{reason.value}:{rest_id}"
    return f"{outing_id}:{reason.value}"
