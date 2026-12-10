"""접근 규칙: 기기 끊기 권한 판단."""
from app.domain.entities import ChildConnection, Person
from app.domain.enums import ConnectionStatus


def parent_can_disconnect(requester: Person, owner: Person) -> bool:
    """같은 부부(본인 · 배우자)의 기기만 끊을 수 있음."""
    return requester.couple_id is not None and requester.couple_id == owner.couple_id


def child_can_disconnect(child_id: str, owner_id: str, connections: list[ChildConnection]) -> bool:
    """연결을 수락한 부모님의 기기만 자녀가 끊을 수 있음."""
    return any(c.child_id == child_id and c.parent_id == owner_id and c.status == ConnectionStatus.ACCEPTED
               for c in connections)


def accepted_parent_ids(connections: list[ChildConnection]) -> list[str]:
    """수락한 부모님 번호 목록을 반환함."""
    return sorted({c.parent_id for c in connections if c.status == ConnectionStatus.ACCEPTED})
