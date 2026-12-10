"""인증 서비스: 휴대폰 첫 연결 · 간편 핀 · 토큰 갱신 · 운영자 로컬 로그인."""
from datetime import timedelta

from app.application.models.api import (
    DeviceInfo,
    FirstConnectionResponse,
    OperatorTokenResponse,
    PinSetupResponse,
    TokenResponse,
)
from app.application.models.auth import TokenClaims, TokenPair
from app.application.models.common import MemberError, conflict, locked, not_found, unauthorized
from app.application.ports import OperatorDirectoryPort
from app.application.services.context import MemberContext
from app.application.services.outbox_factory import first_login_completed, sms_job
from app.domain.credential_rules import (
    CodeCheck,
    check_code,
    is_locked,
    record_pin_failure,
    record_pin_success,
    remaining_attempts,
)
from app.domain.entities import Device, Person
from app.domain.enums import (
    CodePurpose,
    ConnectionStatus,
    DeviceStatus,
    OperatorRole,
    PersonStatus,
    SmsKind,
    VisibilityItem,
)
from app.domain.message_rules import render

DEVICE_DISCONNECTED = "DEVICE_DISCONNECTED"


class AuthService:
    """부모님 기기 인증과 운영자 로컬 로그인을 맡음."""

    def __init__(self, ctx: MemberContext, operators: OperatorDirectoryPort, operator_login_enabled: bool):
        self.ctx = ctx
        self.operators = operators
        self.operator_login_enabled = operator_login_enabled

    def _disconnect(self, device: Device) -> None:
        """기기를 끊고 갱신 토큰을 폐기하며 폐기 목록에 올림."""
        now = self.ctx.clock.now()
        device.status, device.refresh_token_hash = DeviceStatus.DISCONNECTED, None
        self.ctx.devices.update(device)
        self.ctx.revocations.revoke(device.device_id, now)

    def _token_response(self, pair: TokenPair) -> TokenResponse:
        return TokenResponse(access_token=pair.access.token, access_token_expires_in=pair.access.expires_in,
                             refresh_token=pair.refresh_token)

    def _issue_pair(self, person: Person, device: Device) -> TokenPair:
        policy = self.ctx.policy()
        pair = self.ctx.tokens.issue_parent_tokens(person.person_id, person.couple_id or "", device.device_id,
                                                   policy.access_token_ttl_seconds, policy.refresh_token_ttl_days)
        device.refresh_token_hash = self.ctx.hasher.digest(pair.refresh_token)
        return pair

    # ---- 휴대폰 첫 연결 -------------------------------------------------------------------------------------------

    def first_connection(self, phone: str, start_code: str, info: DeviceInfo) -> FirstConnectionResponse:
        """시작번호로 휴대폰을 처음 연결함. 기존 기기는 끊고 연결 단계 토큰(동의 · 핀 설정 전용)을 발급함."""
        response: FirstConnectionResponse | None = None
        with self.ctx.uow.transaction():
            policy, now = self.ctx.policy(), self.ctx.clock.now()
            code = self.ctx.codes.latest(CodePurpose.START_CODE, phone_number=phone)
            person = self.ctx.couples.find_person_by_phone(phone)
            if code is None or person is None or person.couple_id is None:
                raise MemberError("CODE_MISMATCH", "번호가 맞지 않아요", 400, remaining_attempts=0)
            outcome = check_code(code, self.ctx.hasher.verify_secret(start_code, code.code_hash), now,
                                 policy.start_code_attempts)
            self.ctx.codes.update(code)
            if outcome == CodeCheck.OK:
                for old in self.ctx.devices.list_by_persons([person.person_id]):
                    if old.status != DeviceStatus.DISCONNECTED:
                        self._disconnect(old)
                consented = person.status == PersonStatus.CONSENTED
                device = Device(device_id=self.ctx.random.new_id(), person_id=person.person_id, platform=info.platform,
                                push_token=info.push_token, model=info.model, app_version=info.app_version,
                                status=DeviceStatus.AWAITING_PIN if consented else DeviceStatus.AWAITING_CONSENT,
                                connected_at=now, last_seen_at=now)
                self.ctx.devices.add(device)
                setup = self.ctx.tokens.issue_setup_token(person.person_id, person.couple_id, device.device_id,
                                                          policy.setup_token_ttl_seconds)
                self.ctx.audit(person.person_id, "PARENT", "DEVICE_FIRST_CONNECTED", device.device_id)
                response = FirstConnectionResponse(device_id=device.device_id, setup_token=setup.token,
                                                   setup_token_expires_in=setup.expires_in,
                                                   next_step="PIN_SETUP" if consented else "CONSENT")
        if outcome in (CodeCheck.LOCKED, CodeCheck.LOCKED_NOW):
            raise locked(code.locked_until)
        if outcome in (CodeCheck.USED, CodeCheck.EXPIRED):
            raise MemberError("START_CODE_EXPIRED", "시작번호가 지났거나 이미 썼어요. 자녀분께 다시 받아 주세요", 410)
        if outcome == CodeCheck.MISMATCH:
            raise MemberError("CODE_MISMATCH", "번호가 맞지 않아요", 400, remaining_attempts=remaining_attempts(
                code.failed_count, policy.start_code_attempts.max_failures))
        assert response is not None
        return response

    # ---- 간편 핀 --------------------------------------------------------------------------------------------------

    def setup_pin(self, claims: TokenClaims, pin: str) -> PinSetupResponse:
        """간편 핀을 정하고 첫 로그인을 마침. 첫 시작 시각 기록 · 측정 사건 · 시작 알림 문자를 적재함."""
        with self.ctx.uow.transaction():
            now = self.ctx.clock.now()
            device = self.ctx.devices.get(claims.device_id or "", for_update=True)
            person = self.ctx.couples.get_person(claims.subject, for_update=True)
            if device is None or person is None or device.person_id != person.person_id:
                raise unauthorized("UNAUTHORIZED", "다시 연결해 주세요")
            if device.status == DeviceStatus.DISCONNECTED:
                raise unauthorized(DEVICE_DISCONNECTED, "연결이 끊긴 휴대폰이에요")
            if device.status == DeviceStatus.AWAITING_CONSENT:
                raise conflict("CONSENT_REQUIRED", "동의를 먼저 해 주세요")
            if device.status == DeviceStatus.CONNECTED:
                raise conflict("PIN_ALREADY_SET", "이미 간편 핀을 정했어요")
            device.pin_hash = self.ctx.hasher.hash_secret(pin)
            device.status, device.last_seen_at = DeviceStatus.CONNECTED, now
            pair = self._issue_pair(person, device)
            self.ctx.devices.update(device)
            first_time = person.first_started_at is None
            if first_time:
                person.first_started_at = now
                person.delete_scheduled_at = None
                self.ctx.couples.update_person(person)
                couple = self.ctx.couples.get_couple(person.couple_id or "")
                if couple is not None:
                    self.ctx.outbox.add(first_login_completed(self.ctx.random.new_id(), now, couple.pseudonym_id))
                self._enqueue_started_notice(person)
            response = PinSetupResponse(**self._token_response(pair).model_dump(), first_login_completed=True)
            return response

    def _enqueue_started_notice(self, person: Person) -> None:
        """연결을 수락했고 시작 알림 공개 항목을 켠 자녀에게 시작 알림 문자 작업을 적재함(UFR-MEMB-050)."""
        policy, texts, now = self.ctx.policy(), self.ctx.texts(), self.ctx.clock.now()
        item = VisibilityItem(policy.start_notice_item)
        for conn in self.ctx.children.list_connections(parent_ids=[person.person_id], status=ConnectionStatus.ACCEPTED):
            setting = self.ctx.children.get_visibility(person.person_id, conn.child_id)
            child = self.ctx.children.get_child(conn.child_id)
            if setting is None or item not in setting.enabled_items or child is None:
                continue
            text = render(texts.template("PARENT_STARTED"), {"app_name": texts.value("text.app_name"),
                                                             "parent_appellation": conn.parent_appellation})
            self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.PARENT_STARTED, child.phone_number,
                                        text, None, secret_text=False))

    def pin_login(self, device_id: str, pin: str) -> TokenResponse:
        """간편 핀으로 로그인함. 연속 5회 · 누적 단계로 잠그고, 맞으면 갱신 토큰을 교체함."""
        response: TokenResponse | None = None
        error: MemberError | None = None
        with self.ctx.uow.transaction():
            policy, now = self.ctx.policy(), self.ctx.clock.now()
            device = self.ctx.devices.get(device_id, for_update=True)
            if device is None:
                raise unauthorized("UNAUTHORIZED", "연결된 휴대폰이 아니에요")
            if device.status == DeviceStatus.DISCONNECTED:
                raise unauthorized(DEVICE_DISCONNECTED, "연결이 끊긴 휴대폰이에요")
            if device.status != DeviceStatus.CONNECTED or device.pin_hash is None:
                raise unauthorized("PIN_SETUP_REQUIRED", "간편 핀을 먼저 정해 주세요")
            if is_locked(device.locked_until, now):
                raise locked(device.locked_until)
            person = self.ctx.couples.get_person(device.person_id)
            if person is None:
                raise unauthorized(DEVICE_DISCONNECTED, "연결이 끊긴 휴대폰이에요")
            if self.ctx.hasher.verify_secret(pin, device.pin_hash):
                record_pin_success(device, now)
                response = self._token_response(self._issue_pair(person, device))
            elif record_pin_failure(device, now, policy.pin_attempts, policy.pin_lock_steps):
                error = locked(device.locked_until)
            else:
                error = MemberError("CODE_MISMATCH", "간편 핀이 맞지 않아요", 400, remaining_attempts=remaining_attempts(
                    device.consecutive_failures, policy.pin_attempts.max_failures))
            self.ctx.devices.update(device)
        if error is not None:
            raise error
        assert response is not None
        return response

    def refresh(self, device_id: str, refresh_token: str) -> TokenResponse:
        """갱신 토큰을 교체함. 다른 값(재사용 · 위조)이면 저장된 갱신 토큰을 폐기하고 401."""
        reused = False
        with self.ctx.uow.transaction():
            device = self.ctx.devices.get(device_id, for_update=True)
            info = self.ctx.tokens.read_refresh_token(refresh_token)
            if device is None or info is None or info.device_id != device_id:
                raise unauthorized("UNAUTHORIZED", "다시 로그인해 주세요")
            if device.status != DeviceStatus.CONNECTED:
                raise unauthorized(DEVICE_DISCONNECTED, "연결이 끊긴 휴대폰이에요")
            person = self.ctx.couples.get_person(device.person_id)
            if person is None:
                raise unauthorized(DEVICE_DISCONNECTED, "연결이 끊긴 휴대폰이에요")
            if device.refresh_token_hash is None or self.ctx.hasher.digest(refresh_token) != device.refresh_token_hash:
                device.refresh_token_hash = None
                reused = True
                self.ctx.audit(person.person_id, "PARENT", "REFRESH_TOKEN_REUSED", device.device_id)
                response = None
            else:
                device.last_seen_at = self.ctx.clock.now()
                response = self._token_response(self._issue_pair(person, device))
            self.ctx.devices.update(device)
        if reused or response is None:
            raise unauthorized("TOKEN_REUSED", "간편 핀으로 다시 로그인해 주세요")
        return response

    def ensure_device_active(self, claims: TokenClaims) -> None:
        """부모님 · 연결 단계 토큰의 기기가 끊겼으면 401 DEVICE_DISCONNECTED."""
        with self.ctx.uow.transaction():
            device = self.ctx.devices.get(claims.device_id or "")
            if device is None or device.status == DeviceStatus.DISCONNECTED or device.person_id != claims.subject:
                raise unauthorized(DEVICE_DISCONNECTED, "연결이 끊긴 휴대폰이에요")

    # ---- 운영자 로컬 로그인 ---------------------------------------------------------------------------------------

    def operator_login(self, operator_id: str, access_code: str) -> OperatorTokenResponse:
        """운영자 로컬 로그인(로컬 전용, 꺼져 있으면 404). 정해진 횟수 넘게 틀리면 잠시 429."""
        if not self.operator_login_enabled:
            raise not_found("없는 창구예요")
        error: MemberError | None = None
        with self.ctx.uow.transaction():
            policy, now = self.ctx.policy(), self.ctx.clock.now()
            window = now - timedelta(minutes=policy.operator_login_attempts.lock_minutes)
            failures = self.ctx.audits.count_since("OPERATOR_LOGIN_FAILED", operator_id, window)
            if failures >= policy.operator_login_attempts.max_failures:
                last = self.ctx.audits.latest_time("OPERATOR_LOGIN_FAILED", operator_id) or now
                wait = int((last + timedelta(minutes=policy.operator_login_attempts.lock_minutes) - now).total_seconds())
                raise MemberError("TOO_MANY_ATTEMPTS", "잠시 뒤 다시 해 주세요", 429, retry_after_seconds=max(1, wait))
            account = self.operators.find(operator_id)
            if account is None or not self.ctx.hasher.verify_secret(access_code, account.access_code_hash):
                self.ctx.audit(operator_id, "OPERATOR", "OPERATOR_LOGIN_FAILED", operator_id)
                error = unauthorized("UNAUTHORIZED", "운영자 번호 또는 출입 번호가 맞지 않아요")
            else:
                self.ctx.audit(operator_id, "OPERATOR", "OPERATOR_LOGIN", operator_id)
        if error is not None or account is None:
            raise error or unauthorized("UNAUTHORIZED", "운영자 번호 또는 출입 번호가 맞지 않아요")
        roles = [OperatorRole(role) for role in account.roles]
        issued = self.ctx.tokens.issue_operator_token(operator_id, [r.value for r in roles],
                                                      policy.operator_token_ttl_seconds)
        return OperatorTokenResponse(access_token=issued.token, access_token_expires_in=issued.expires_in,
                                     operator_id=operator_id, roles=roles)
