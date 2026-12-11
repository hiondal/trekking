"""미동의 정리 서비스: 6일째 자녀 안내(한 번)와 7일 지난 미동의 정보 삭제(UFR-MEMB-020 · 040)."""
import logging
from datetime import timedelta

from app.application.models.messaging import CleanupResult
from app.application.services.context import MemberContext
from app.application.services.outbox_factory import sms_job
from app.application.services.person_removal import remove_person
from app.domain.entities import Person
from app.domain.enums import SmsKind
from app.domain.message_rules import render

logger = logging.getLogger(__name__)
PENDING_DELETE_REASON = "7일 미동의"
JOB_ACTOR = "PendingCleanupJob"


class PendingCleanupService:
    """하루 1회 실행하는 정리 작업. 삭제를 먼저 하고 남은 사람에게만 안내를 보내며, 한 사람의 실패가 다른 사람을 막지 않음."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def run_once(self) -> CleanupResult:
        """삭제 → 안내 순서로 한 번 실행하고 건수를 반환함. 놓친 대상은 다음 실행에서 다시 잡힘."""
        deleted = self._delete_expired()
        noticed = self._notify_day6()
        return CleanupResult(noticed=noticed, deleted=deleted)

    def _delete_expired(self) -> int:
        deleted = 0
        with self.ctx.uow.transaction():
            targets = self.ctx.couples.list_expired_pending(self.ctx.clock.now())
        for person in targets:
            try:
                with self.ctx.uow.transaction():
                    remove_person(self.ctx, person, JOB_ACTOR, "SYSTEM", PENDING_DELETE_REASON)
                deleted += 1
            except Exception:  # noqa: BLE001 - 한 사람의 실패는 기록하고 다음 사람으로 넘어감
                logger.exception("미동의 정보 삭제 실패 person_id=%s", person.person_id)
        return deleted

    def _notify_day6(self) -> int:
        policy = self.ctx.policy()
        with self.ctx.uow.transaction():
            now = self.ctx.clock.now()
            targets = self.ctx.couples.list_notice_targets(now + timedelta(hours=policy.pending_notice_before_hours))
            return sum(1 for person in targets if self._notify(person))

    def _notify(self, person: Person) -> bool:
        child = self.ctx.children.get_child(person.registered_by_child_id)
        now = self.ctx.clock.now()
        person.day6_notice_sent_at = now  # 문자가 실패해도 다음 날 다시 보내지 않는 한 번 원칙
        self.ctx.couples.update_person(person)
        if child is None:
            return False
        texts = self.ctx.texts()
        text = render(texts.template("DAY6_NOTICE"), {"app_name": texts.value("text.app_name"),
                                                      "parent_appellation": person.appellation})
        self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.DAY6_NOTICE, child.phone_number, text,
                                    None, secret_text=False))
        return True
