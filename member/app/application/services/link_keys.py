"""자녀 링크 열쇠 발급 도우미(대리등록 · 재발급 · 연결 수락 공용)."""
from datetime import datetime, timedelta

from app.application.services.context import MemberContext
from app.domain.access_rules import accepted_parent_ids
from app.domain.entities import ChildLinkKey
from app.domain.enums import LinkScope


def issue_link_key(ctx: MemberContext, child_id: str, revoke_previous: bool) -> tuple[str, datetime]:
    """링크 열쇠를 새로 발급해 해시만 저장하고 (원문, 만료 시각)을 반환함.

    수락한 부모님 번호(accepted_parent_ids)를 클레임에 실어 다른 서비스가 응원 대상 확인에 씀.
    """
    now = ctx.clock.now()
    policy = ctx.policy()
    if revoke_previous:
        ctx.children.revoke_link_keys(child_id, now)
    key_id = ctx.random.new_id()
    expires_at = now + timedelta(hours=policy.link_key_ttl_hours)
    scopes = [scope.value for scope in LinkScope]
    parents = accepted_parent_ids(ctx.children.list_connections(child_id=child_id))
    raw = ctx.tokens.issue_child_link_key(key_id, child_id, scopes, parents, expires_at)
    ctx.children.add_link_key(ChildLinkKey(key_id=key_id, child_id=child_id, key_hash=ctx.hasher.digest(raw),
                                           scopes=scopes, expires_at=expires_at))
    return raw, expires_at


def link_url(ctx: MemberContext, raw_key: str) -> str:
    """문자에 넣을 자녀 링크 주소를 설정 틀로 만듦."""
    return ctx.texts().value("text.child_link_url").format(key=raw_key)
