"""나들이 시작 · 준비 규칙."""

from app.domain.walk.entities import Outing
from app.domain.walk.enums import OutingStatus, ParticipantStatus


def all_ready(outing: Outing) -> bool:
    """두 분 모두 준비(권한 허용 포함)됐는지 판정."""
    if not outing.participants:
        return False
    return all(
        p.status == ParticipantStatus.READY and p.permissions_granted and p.location_consent_version
        for p in outing.participants
    )


def status_after_join(current: OutingStatus) -> OutingStatus:
    """배우자가 참여한 뒤 나들이 상태."""
    if current == OutingStatus.WAITING_PARTNER:
        return OutingStatus.WAITING_READY
    return current


def is_closed(outing: Outing) -> bool:
    """나들이가 끝났는지(종료 · 중단) 판정."""
    return outing.status in (OutingStatus.ENDED, OutingStatus.STOPPED)
