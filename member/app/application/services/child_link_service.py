"""자녀 링크 서비스: 링크 화면 · 자녀 번호 재확인 · 연결 요청 · 결과 · 새 링크(UFR-MEMB-090)."""
from datetime import timedelta

from app.application.models.api import (
    AcceptedResponse,
    ChildConnectionRequest,
    ChildConnectionRequestItem,
    ChildConnectionRequestResponse,
    ChildConnectionResultItem,
    ChildConnectionResultResponse,
    ChildDeviceVerificationResponse,
    ChildLinkParent,
    ChildLinkViewResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import MemberError, locked, not_found, unauthorized
from app.application.services.context import MemberContext
from app.application.services.link_keys import issue_link_key, link_url
from app.application.services.outbox_factory import sms_job
from app.domain.credential_rules import CodeCheck, check_code, remaining_attempts
from app.domain.entities import Child, ChildConnection, ChildLinkKey, VerificationCode
from app.domain.enums import CodePurpose, ConnectionStatus, SmsKind
from app.domain.message_rules import render
from app.domain.signup_rules import remaining_resends, resends_used_today
from app.domain.time_rules import local_day_start

CHILD_DEVICE_VERIFICATION_REQUIRED = "CHILD_DEVICE_VERIFICATION_REQUIRED"
_RESULT_STATUS = {
    ConnectionStatus.ACCEPTED: "CONNECTED",
    ConnectionStatus.REJECTED: "NOT_CONNECTED",
    ConnectionStatus.PENDING: "WAITING",
}


class ChildLinkService:
    """자녀 링크 열쇠로 부르는 연결 요청 흐름."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def ensure_key_active(self, claims: TokenClaims) -> None:
        """링크 열쇠 기록이 폐기 · 만료되지 않았는지 확인함. 아니면 401."""
        with self.ctx.uow.transaction():
            key = self.ctx.children.get_link_key(claims.key_id or "")
            if key is None or key.child_id != claims.subject or key.revoked_at is not None \
                    or key.expires_at <= self.ctx.clock.now():
                raise unauthorized("LINK_EXPIRED", "링크가 지났어요. 새 링크를 받아 주세요")

    def key_is_active(self, key_id: str, child_id: str) -> bool:
        """S-3 계열 내부 조회: 열쇠가 해당 자녀 것이고 폐기 · 만료되지 않았으면 True."""
        with self.ctx.uow.transaction():
            key = self.ctx.children.get_link_key(key_id)
            return (
                key is not None
                and key.child_id == child_id
                and key.revoked_at is None
                and key.expires_at > self.ctx.clock.now()
            )

    def _child_and_key(self, claims: TokenClaims) -> tuple[Child, ChildLinkKey]:
        child = self.ctx.children.get_child(claims.subject)
        key = self.ctx.children.get_link_key(claims.key_id or "")
        if child is None or key is None:
            raise unauthorized("LINK_EXPIRED", "링크가 지났어요. 새 링크를 받아 주세요")
        return child, key

    def open(self, claims: TokenClaims, device_marker: str) -> ChildLinkViewResponse:
        """링크 화면을 엶. 처음 연 기기와 다른 휴대폰이면 자녀 번호 확인번호를 보내고 401."""
        needs_verification = False
        with self.ctx.uow.transaction():
            child, key = self._child_and_key(claims)
            if key.first_device_marker is None:
                key.first_device_marker = device_marker
                self.ctx.children.update_link_key(key)
            elif device_marker != key.first_device_marker and device_marker not in key.verified_device_markers:
                needs_verification = True
                self._send_device_code(child)
            if not needs_verification:
                parents = self.ctx.couples.list_persons_by_child(child.child_id)
                latest = self._latest_by_parent(self.ctx.children.list_connections(child_id=child.child_id))
                view = ChildLinkViewResponse(parents=[ChildLinkParent(
                    parent_id=p.person_id, appellation=p.appellation,
                    request_status=latest[p.person_id].status.value if p.person_id in latest else "NONE")  # type: ignore[arg-type]
                    for p in parents])
        if needs_verification:
            raise unauthorized(CHILD_DEVICE_VERIFICATION_REQUIRED, "자녀분 번호로 보낸 확인번호를 넣어 주세요")
        return view

    @staticmethod
    def _latest_by_parent(connections: list[ChildConnection]) -> dict[str, ChildConnection]:
        latest: dict[str, ChildConnection] = {}
        for conn in connections:
            if conn.parent_id not in latest or conn.requested_at >= latest[conn.parent_id].requested_at:
                latest[conn.parent_id] = conn
        return latest

    def _send_device_code(self, child: Child) -> None:
        """자녀 번호 재확인 확인번호를 만들고 문자 작업을 적재함. 유효한 번호가 있으면 다시 보내지 않음(하루 한도)."""
        policy, now = self.ctx.policy(), self.ctx.clock.now()
        current = self.ctx.codes.latest(CodePurpose.CHILD_DEVICE, child_id=child.child_id)
        if current is not None and current.used_at is None and current.expires_at > now:
            return
        day_start = local_day_start(now, policy.utc_offset_hours)
        issued_today = self.ctx.codes.count_issued(CodePurpose.CHILD_DEVICE, child.phone_number, since=day_start)
        if remaining_resends(resends_used_today(issued_today, True), policy.resend_daily_limit) <= 0:
            return
        self.ctx.codes.revoke_active(CodePurpose.CHILD_DEVICE, now, child_id=child.child_id)
        code = self.ctx.random.numeric_code(policy.sms_code_length)
        self.ctx.codes.add(VerificationCode(
            code_id=self.ctx.random.new_id(), purpose=CodePurpose.CHILD_DEVICE, phone_number=child.phone_number,
            code_hash=self.ctx.hasher.hash_secret(code), issued_at=now,
            expires_at=now + timedelta(minutes=policy.child_device_code_ttl_minutes), child_id=child.child_id))
        texts = self.ctx.texts()
        text = render(texts.template("CHILD_DEVICE_CODE"), {"app_name": texts.value("text.app_name"), "code": code})
        self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.VERIFICATION_CODE, child.phone_number,
                                    text, None, secret_text=True))

    def verify_device(self, claims: TokenClaims, device_marker: str, entered: str) -> ChildDeviceVerificationResponse:
        """자녀 번호 재확인 번호를 확인하고 이 기기 표시값을 확인 완료 목록에 더함."""
        with self.ctx.uow.transaction():
            policy, now = self.ctx.policy(), self.ctx.clock.now()
            child, key = self._child_and_key(claims)
            code = self.ctx.codes.latest(CodePurpose.CHILD_DEVICE, child_id=child.child_id)
            if code is None:
                raise MemberError("CODE_MISMATCH", "확인번호를 다시 받아 주세요", 400, remaining_attempts=0)
            outcome = check_code(code, self.ctx.hasher.verify_secret(entered, code.code_hash), now,
                                 policy.sms_code_attempts)
            self.ctx.codes.update(code)
            if outcome == CodeCheck.OK and device_marker not in key.verified_device_markers:
                key.verified_device_markers.append(device_marker)
                self.ctx.children.update_link_key(key)
        if outcome in (CodeCheck.LOCKED, CodeCheck.LOCKED_NOW):
            raise locked(code.locked_until)
        if outcome == CodeCheck.MISMATCH:
            raise MemberError("CODE_MISMATCH", "번호가 맞지 않아요", 400, remaining_attempts=remaining_attempts(
                code.failed_count, policy.sms_code_attempts.max_failures))
        if outcome != CodeCheck.OK:
            raise MemberError("CODE_MISMATCH", "확인번호를 다시 받아 주세요", 400, remaining_attempts=0)
        return ChildDeviceVerificationResponse(verified=True)

    def request_connection(self, claims: TokenClaims, request: ChildConnectionRequest) -> ChildConnectionRequestResponse:
        """고른 부모님마다 연결 요청을 저장함. 진행 중 요청이 있으면 한 건으로 묶고 시각만 갱신(자동 연결 없음)."""
        with self.ctx.uow.transaction():
            now = self.ctx.clock.now()
            child, _ = self._child_and_key(claims)
            mine = {p.person_id: p for p in self.ctx.couples.list_persons_by_child(child.child_id)}
            missing = [pid for pid in request.parent_ids if pid not in mine]
            if missing:
                raise not_found("고른 부모님을 찾지 못했어요")
            child.name, child.appellation = request.child_name, request.child_appellation
            self.ctx.children.update_child(child)
            pending = {c.parent_id: c for c in self.ctx.children.list_connections(
                child_id=child.child_id, status=ConnectionStatus.PENDING)}
            items: list[ChildConnectionRequestItem] = []
            for parent_id in dict.fromkeys(request.parent_ids):
                conn = pending.get(parent_id)
                if conn is not None:
                    conn.requested_at, conn.child_name = now, request.child_name
                    conn.child_appellation = request.child_appellation
                    self.ctx.children.update_connection(conn)
                else:
                    conn = ChildConnection(request_id=self.ctx.random.new_id(), child_id=child.child_id,
                                           parent_id=parent_id, parent_appellation=mine[parent_id].appellation,
                                           child_name=request.child_name, child_appellation=request.child_appellation,
                                           status=ConnectionStatus.PENDING, requested_at=now)
                    self.ctx.children.add_connection(conn)
                items.append(ChildConnectionRequestItem(request_id=conn.request_id, parent_id=parent_id,
                                                        status="PENDING"))
            self.ctx.audit(child.child_id, "CHILD", "CONNECTION_REQUESTED", child.child_id)
            return ChildConnectionRequestResponse(requests=items)

    def results(self, claims: TokenClaims) -> ChildConnectionResultResponse:
        """부모님별 '연결됨' · '연결되지 않았어요' · '기다리는 중'을 반환함(문자 실패와 상관없이 조회 가능)."""
        with self.ctx.uow.transaction():
            child, _ = self._child_and_key(claims)
            latest = self._latest_by_parent(self.ctx.children.list_connections(child_id=child.child_id))
            return ChildConnectionResultResponse(results=[
                ChildConnectionResultItem(parent_appellation=c.parent_appellation,
                                          status=_RESULT_STATUS[c.status])  # type: ignore[arg-type]
                for c in latest.values()])

    def reissue(self, child_phone: str) -> AcceptedResponse:
        """등록된 자녀 번호면 앞 열쇠를 폐기하고 새 링크 문자를 적재함. 등록 여부와 상관없이 같은 202 응답."""
        with self.ctx.uow.transaction():
            child = self.ctx.children.find_child_by_phone(child_phone)
            if child is not None:
                raw, _ = issue_link_key(self.ctx, child.child_id, revoke_previous=True)
                texts = self.ctx.texts()
                text = render(texts.template("LINK_REISSUE"), {"app_name": texts.value("text.app_name"),
                                                               "link_url": link_url(self.ctx, raw)})
                self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), self.ctx.clock.now(), SmsKind.LINK_REISSUE,
                                            child.phone_number, text, None, secret_text=True))
                self.ctx.audit(child.child_id, "CHILD", "LINK_REISSUED", child.child_id)
        return AcceptedResponse(accepted=True, message=self.ctx.texts().value("text.reissue_accepted"))
