"""마침 문자 서비스: 나들이 마침 사건(E-5)을 받아, 공개를 켠 자녀에게만 안내 문자 작업을 적재함(UFR-WALK-340)."""
import json

from app.application.models.api import OutingFinishedEvent
from app.application.services.context import MemberContext
from app.application.services.outbox_factory import sms_job
from app.domain.entities import ChildConnection, Person
from app.domain.enums import ConnectionStatus, SmsKind, VisibilityItem
from app.domain.message_rules import join_appellations, render

OUTING_FINISHED_EVENT = "OutingFinished"
_SHOWN_ITEMS = (VisibilityItem.OUTING_FINISHED, VisibilityItem.REST_COUNT)


class FinishNoticeService:
    """걷는 중에는 아무것도 보내지 않고, 마침 사건을 받은 뒤에만 문자 작업을 만듦."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def handle(self, body: str) -> bool:
        """사건 한 건을 처리함. 이미 처리한 사건이면 건너뛰고 False, 처리했으면 True를 반환함.

        예외: 본문이 사건 형식이 아니면 ValueError(pydantic ValidationError 포함)를 그대로 올림(대기열이 재전달 후 DLQ로 보냄).
        방법: 사건 번호 기록과 문자 작업 적재를 한 트랜잭션에 둠. 문구에는 켠 항목(끝낸 일 · 쉼 횟수 합계)만 넣음.
        """
        if self._other_event_type(body):
            return False  # 구독 대상이 아닌 사건은 건너뜀(대기열에서 지워 재전달 · DLQ 소음을 막음)
        event = OutingFinishedEvent.model_validate_json(body)
        with self.ctx.uow.transaction():
            now = self.ctx.clock.now()
            if not self.ctx.processed.mark_processed(event.event_id, OUTING_FINISHED_EVENT, now):
                return False
            people = self.ctx.couples.list_persons_by_couple(event.couple_id)
            by_id = {p.person_id: p for p in people}
            accepted = self.ctx.children.list_connections(parent_ids=list(by_id), status=ConnectionStatus.ACCEPTED)
            for child_id in dict.fromkeys(c.child_id for c in accepted):
                self._notify_child(event, child_id, [c for c in accepted if c.child_id == child_id], by_id)
            return True

    @staticmethod
    def _other_event_type(body: str) -> bool:
        """본문이 JSON 객체이고 event_type이 OutingFinished가 아니면 True."""
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return False
        return isinstance(data, dict) and "event_type" in data and data["event_type"] != OUTING_FINISHED_EVENT

    def _notify_child(self, event: OutingFinishedEvent, child_id: str, connections: list[ChildConnection],
                      people: dict[str, Person]) -> None:
        child = self.ctx.children.get_child(child_id)
        if child is None:
            return
        shown: list[str] = []
        items: set[VisibilityItem] = set()
        for conn in connections:
            setting = self.ctx.children.get_visibility(conn.parent_id, child_id)
            enabled = {i for i in (setting.enabled_items if setting else []) if i in _SHOWN_ITEMS}
            if enabled and conn.parent_appellation not in shown:
                shown.append(conn.parent_appellation)
                items |= enabled
        if not shown:
            return
        texts = self.ctx.texts()
        details: list[str] = []
        if VisibilityItem.OUTING_FINISHED in items:
            details.append(texts.value("text.finish.completed" if event.completed_to_end else "text.finish.partial"))
        if VisibilityItem.REST_COUNT in items:
            details.append(render(texts.value("text.finish.rest_count"), {"rest_count": str(event.rest_count)}))
        text = render(texts.template("FINISH_NOTICE"), {
            "app_name": texts.value("text.app_name"),
            "parents": join_appellations(shown, texts.value("text.finish.parent_separator")),
            "details": " ".join(details),
        })
        self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), self.ctx.clock.now(), SmsKind.FINISH_NOTICE,
                                    child.phone_number, text, None, secret_text=False))
