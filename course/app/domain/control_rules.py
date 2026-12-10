"""통제 상태 판정 규칙(NFR-E05 · NFR-D04). 출처별 마지막 성공값으로 코스 통제 상태를 정함."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from app.domain.entities import ControlSource
from app.domain.enums import BlockReason, ControlStatus


def is_source_stale(source: ControlSource, now: datetime, stale_after_hours: int) -> bool:
    """출처의 마지막 성공 시각이 기준 시간을 넘었는지 판정함.

    인자: stale_after_hours는 설정값(기본 72). 정확히 72시간은 아직 유효, 72시간을 넘으면 오래됨.
    반환값: 한 번도 성공하지 못했으면 True임.
    """
    if source.last_success_at is None:
        return True
    return now - source.last_success_at > timedelta(hours=stale_after_hours)


def decide_control_status(sources: list[ControlSource], now: datetime, stale_after_hours: int) -> ControlStatus:
    """출처 목록으로 코스 통제 상태를 판정함.

    방법: 한 출처라도 통제 중이면 CONTROLLED. 아니면 한 출처라도 값이 없거나 오래되면 UNVERIFIABLE,
    모두 최신이고 통제 없음이면 NOT_CONTROLLED. 출처 목록이 비면 확인할 근거가 없어 UNVERIFIABLE임.
    """
    if not sources:
        return ControlStatus.UNVERIFIABLE
    if any(source.is_controlled is True for source in sources):
        return ControlStatus.CONTROLLED
    for source in sources:
        if source.is_controlled is None or is_source_stale(source, now, stale_after_hours):
            return ControlStatus.UNVERIFIABLE
    return ControlStatus.NOT_CONTROLLED


def departure_block_reason(
    sources: list[ControlSource], now: datetime, stale_after_hours: int
) -> BlockReason | None:
    """출발 확인(S-2)의 막음 까닭을 정함. 막지 않으면 None.

    방법: 통제 중 → CONTROLLED, 한 번도 확인 못 한 출처 → CONTROL_UNVERIFIABLE,
    확인은 했지만 기준(3일)을 넘은 출처 → CONTROL_INFO_STALE 순서로 판정함.
    """
    if not sources:
        return BlockReason.CONTROL_UNVERIFIABLE
    if any(source.is_controlled is True for source in sources):
        return BlockReason.CONTROLLED
    if any(source.is_controlled is None or source.last_success_at is None for source in sources):
        return BlockReason.CONTROL_UNVERIFIABLE
    if any(is_source_stale(source, now, stale_after_hours) for source in sources):
        return BlockReason.CONTROL_INFO_STALE
    return None


def is_within_periods(today: date, periods: list[tuple[str, str]]) -> bool:
    """오늘이 'MM-DD' 시작 · 끝 기간(양 끝 포함) 안에 드는지 판정함(산불조심기간 등).

    예시: ("11-01", "12-15")에 12-15는 포함, 12-16은 제외. 해를 넘는 기간("12-01", "02-15")도 처리함.
    """
    key = today.strftime("%m-%d")
    for start, end in periods:
        if start <= end and start <= key <= end:
            return True
        if start > end and (key >= start or key <= end):
            return True
    return False
