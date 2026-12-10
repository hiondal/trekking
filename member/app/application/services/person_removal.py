"""사람 정보 삭제 도우미(동의 거부 · 미동의 정리 · 탈퇴 공용)."""
from app.application.services.context import MemberContext
from app.domain.entities import Person
from app.domain.enums import DeviceStatus


def remove_person(ctx: MemberContext, person: Person, actor_id: str, actor_role: str, reason: str) -> bool:
    """사람과 딸린 기기 · 번호 · 연결 · 발송 기록을 지우고 감사 기록을 남김. 마지막 분이면 부부도 지우고 True를 반환함."""
    now = ctx.clock.now()
    for device in ctx.devices.list_by_persons([person.person_id]):
        if device.status != DeviceStatus.DISCONNECTED:
            ctx.revocations.revoke(device.device_id, now)
    ctx.sms_logs.delete_by_person(person.person_id)
    ctx.couples.delete_person(person.person_id)
    ctx.audit(actor_id, actor_role, "PERSON_DELETED", person.person_id, reason)
    if person.couple_id and not ctx.couples.list_persons_by_couple(person.couple_id):
        ctx.couples.delete_couple(person.couple_id)
        ctx.audit(actor_id, actor_role, "COUPLE_DELETED", person.couple_id, reason)
        return True
    return False
