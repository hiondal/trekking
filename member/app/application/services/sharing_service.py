"""나눔 서비스: 자녀 연결 수락 · 거절과 자녀 공개 범위 설정(UFR-MEMB-100 · 110)."""
from app.application.models.api import (
    ChildVisibilitySetting,
    ConnectionRequestItem,
    ConnectionRequestListResponse,
    ConnectionResponseResult,
    VisibilityItemState,
    VisibilitySettingsResponse,
    VisibilitySettingUpdateRequest,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import conflict, not_found, unauthorized
from app.application.services.context import MemberContext
from app.application.services.link_keys import issue_link_key, link_url
from app.application.services.outbox_factory import sms_job
from app.domain.entities import ChildConnection, ConsentRecord, Person, VisibilitySetting
from app.domain.enums import (
    ConnectionStatus,
    ConsentRecordKind,
    ConsentRecordStatus,
    SmsKind,
    VisibilityItem,
)
from app.domain.message_rules import render


class SharingService:
    """부모님이 자녀 연결을 수락하고 공개 항목을 켜고 끄는 흐름."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def _me(self, claims: TokenClaims) -> Person:
        me = self.ctx.couples.get_person(claims.subject)
        if me is None:
            raise unauthorized("UNAUTHORIZED", "다시 로그인해 주세요")
        return me

    def pending_requests(self, claims: TokenClaims) -> ConnectionRequestListResponse:
        """내 앞 '대기' 요청 목록(없으면 빈 목록)을 반환함."""
        with self.ctx.uow.transaction():
            me = self._me(claims)
            pending = self.ctx.children.list_connections(parent_ids=[me.person_id], status=ConnectionStatus.PENDING)
            return ConnectionRequestListResponse(requests=[ConnectionRequestItem(
                request_id=c.request_id, child_name=c.child_name, child_appellation=c.child_appellation,
                requested_at=c.requested_at) for c in pending])

    def respond(self, claims: TokenClaims, request_id: str, accept: bool) -> ConnectionResponseResult:
        """연결 요청을 수락 또는 거절함. 수락이면 그 부모님 ↔ 그 자녀만 연결하고 공개 항목은 모두 끈 상태로 둠."""
        with self.ctx.uow.transaction():
            me, now = self._me(claims), self.ctx.clock.now()
            conn = self.ctx.children.get_connection(request_id, for_update=True)
            if conn is None:
                raise not_found("없는 요청이에요")
            if conn.parent_id != me.person_id or conn.status != ConnectionStatus.PENDING:
                raise conflict("REQUEST_NOT_PENDING", "처리할 수 없는 요청이에요")
            conn.status = ConnectionStatus.ACCEPTED if accept else ConnectionStatus.REJECTED
            conn.responded_at = now
            self.ctx.children.update_connection(conn)
            if accept:
                self.ctx.children.save_visibility(VisibilitySetting(parent_id=me.person_id, child_id=conn.child_id,
                                                                    enabled_items=[], updated_at=now))
                self.ctx.consents.add_record(ConsentRecord(
                    record_id=self.ctx.random.new_id(), person_id=me.person_id,
                    kind=ConsentRecordKind.CONNECTION_ACCEPTANCE, status=ConsentRecordStatus.AGREED,
                    recorded_at=now, recorded_by=f"SELF:{me.person_id}", child_id=conn.child_id))
            self._enqueue_result_sms(conn, accept)
            self.ctx.audit(me.person_id, "PARENT", "CONNECTION_ACCEPTED" if accept else "CONNECTION_REJECTED",
                           conn.request_id)
            if accept:
                return ConnectionResponseResult(request_id=conn.request_id, status="ACCEPTED", visibility_all_off=True)
            return ConnectionResponseResult(request_id=conn.request_id, status="REJECTED")

    def _enqueue_result_sms(self, conn: ChildConnection, accept: bool) -> None:
        """자녀에게 결과 문자를 적재함. 수락이면 수락 부모님이 실린 새 링크를 함께 보냄."""
        child = self.ctx.children.get_child(conn.child_id)
        if child is None:
            return
        texts = self.ctx.texts()
        values = {"app_name": texts.value("text.app_name"), "parent_appellation": conn.parent_appellation}
        if accept:
            raw, _ = issue_link_key(self.ctx, child.child_id, revoke_previous=False)
            values["link_url"] = link_url(self.ctx, raw)
            text = render(texts.template("CONNECTION_RESULT_ACCEPTED"), values)
        else:
            text = render(texts.template("CONNECTION_RESULT_REJECTED"), values)
        self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), self.ctx.clock.now(), SmsKind.CONNECTION_RESULT,
                                    child.phone_number, text, None, secret_text=accept))

    def _setting_view(self, conn: ChildConnection, setting: VisibilitySetting | None) -> ChildVisibilitySetting:
        enabled = set(setting.enabled_items) if setting else set()
        return ChildVisibilitySetting(child_id=conn.child_id, child_name=conn.child_name,
                                      child_appellation=conn.child_appellation,
                                      items=[VisibilityItemState(item=item, enabled=item in enabled)
                                             for item in VisibilityItem])

    def settings(self, claims: TokenClaims) -> VisibilitySettingsResponse:
        """수락한 자녀별 3개 항목 상태와 늘 안 보이는 항목 안내를 반환함."""
        with self.ctx.uow.transaction():
            me = self._me(claims)
            accepted = self.ctx.children.list_connections(parent_ids=[me.person_id], status=ConnectionStatus.ACCEPTED)
            settings = {s.child_id: s for s in self.ctx.children.list_visibility([me.person_id])}
            return VisibilitySettingsResponse(
                children=[self._setting_view(c, settings.get(c.child_id)) for c in accepted],
                always_hidden_notice=self.ctx.policy().always_hidden_notice)

    def update(self, claims: TokenClaims, request: VisibilitySettingUpdateRequest) -> ChildVisibilitySetting:
        """수락된 연결이면 항목 하나를 켜고 끄고 정보 공개 동의 기록을 남김. 아니면 409(배우자 설정은 그대로)."""
        with self.ctx.uow.transaction():
            me, now = self._me(claims), self.ctx.clock.now()
            accepted = [c for c in self.ctx.children.list_connections(
                child_id=request.child_id, parent_ids=[me.person_id], status=ConnectionStatus.ACCEPTED)]
            if not accepted:
                raise conflict("CONNECTION_NOT_ACCEPTED", "연결을 수락한 자녀가 아니에요")
            setting = self.ctx.children.get_visibility(me.person_id, request.child_id) or VisibilitySetting(
                parent_id=me.person_id, child_id=request.child_id, enabled_items=[], updated_at=now)
            items = [i for i in setting.enabled_items if i != request.item]
            if request.enabled:
                items.append(request.item)
            setting.enabled_items = [i for i in VisibilityItem if i in items]
            setting.updated_at = now
            self.ctx.children.save_visibility(setting)
            self.ctx.consents.add_record(ConsentRecord(
                record_id=self.ctx.random.new_id(), person_id=me.person_id, kind=ConsentRecordKind.VISIBILITY,
                status=ConsentRecordStatus.AGREED if request.enabled else ConsentRecordStatus.WITHDRAWN,
                recorded_at=now, recorded_by=f"SELF:{me.person_id}", child_id=request.child_id, item=request.item))
            return self._setting_view(accepted[-1], setting)
