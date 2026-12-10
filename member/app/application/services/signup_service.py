"""대리등록 서비스: 번호 등록 · 확인번호 · 닉네임 추천 · 부부 정보 준비 · 시작 문자."""
from datetime import datetime, timedelta

from app.application.models.api import (
    CoupleProfileRequest,
    CoupleProfileResponse,
    NicknameSuggestionResponse,
    ParentRegistrationRequest,
    ParentRegistrationResponse,
    ParentRegistrationResult,
    ResendAcceptedResponse,
    StartMessageStatusItem,
    StartMessageStatusResponse,
    VerificationConfirmResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import (
    ErrorDetail,
    MemberError,
    conflict,
    invalid_input,
    locked,
    not_found,
)
from app.application.models.policy import MemberPolicy
from app.application.services.context import MemberContext
from app.application.services.link_keys import issue_link_key
from app.application.services.outbox_factory import sms_job
from app.domain.credential_rules import CodeCheck, check_code, remaining_attempts
from app.domain.entities import Child, Couple, Person, VerificationCode
from app.domain.enums import CodePurpose, CoupleStatus, PersonStatus, SmsDeliveryStatus, SmsKind
from app.domain.message_rules import render
from app.domain.phone_rules import mask_phone
from app.domain.signup_rules import (
    both_confirmed,
    check_registration,
    is_already_registered,
    remaining_resends,
    resends_used_today,
    unconfirmed_people,
)
from app.domain.time_rules import local_day_start, seconds_until_next_local_day


class SignupService:
    """자녀가 하는 대리등록 흐름(UFR-MEMB-010 · 020 · 030)."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    # ---- 공용 도우미 -------------------------------------------------------------------------------------------

    def _issue_code(self, policy: MemberPolicy, purpose: CodePurpose, phone: str, person_id: str | None,
                    child_id: str | None) -> str:
        """일회용 번호를 새로 만들어 해시만 저장하고 원문을 반환함."""
        now = self.ctx.clock.now()
        if purpose == CodePurpose.START_CODE:
            length, ttl = policy.start_code_length, timedelta(hours=policy.start_code_ttl_hours)
        elif purpose == CodePurpose.CHILD_DEVICE:
            length, ttl = policy.sms_code_length, timedelta(minutes=policy.child_device_code_ttl_minutes)
        else:
            length, ttl = policy.sms_code_length, timedelta(minutes=policy.sms_code_ttl_minutes)
        code = self.ctx.random.numeric_code(length)
        self.ctx.codes.add(VerificationCode(code_id=self.ctx.random.new_id(), purpose=purpose, phone_number=phone,
                                            code_hash=self.ctx.hasher.hash_secret(code), issued_at=now,
                                            expires_at=now + ttl, person_id=person_id, child_id=child_id))
        return code

    def _check_resend_limit(self, policy: MemberPolicy, purpose: CodePurpose, phone: str) -> int:
        """오늘 재발송 한도를 확인하고 이번 요청 뒤 남는 횟수를 반환함. 넘으면 429."""
        now = self.ctx.clock.now()
        day_start = local_day_start(now, policy.utc_offset_hours)
        issued_today = self.ctx.codes.count_issued(purpose, phone, since=day_start)
        issued_before = self.ctx.codes.count_issued(purpose, phone) - issued_today
        used = resends_used_today(issued_today, first_issue_was_today=issued_before == 0)
        if used >= policy.resend_daily_limit:
            raise MemberError("DAILY_LIMIT_EXCEEDED", "오늘은 더 보낼 수 없어요. 내일 다시 해 주세요", 429,
                              retry_after_seconds=seconds_until_next_local_day(now, policy.utc_offset_hours))
        return remaining_resends(used + 1, policy.resend_daily_limit)

    def _child_of(self, claims: TokenClaims) -> Child:
        child = self.ctx.children.get_child(claims.subject)
        if child is None:
            raise MemberError("UNAUTHORIZED", "링크가 더 이상 쓸 수 없어요", 401)
        return child

    def _person_of_child(self, child: Child, phone: str) -> Person:
        person = self.ctx.couples.find_person_by_phone(phone)
        if person is None or person.registered_by_child_id != child.child_id:
            raise not_found("등록한 번호에서 찾지 못했어요")
        return person

    def _verification_text(self, child: Child, code: str) -> str:
        texts = self.ctx.texts()
        return render(texts.template("VERIFICATION_CODE"), {
            "app_name": texts.value("text.app_name"),
            "child_label": child.appellation or texts.value("text.default_child_label"),
            "code": code,
        })

    # ---- 1. 두 분 번호 등록 ---------------------------------------------------------------------------------------

    def register(self, request: ParentRegistrationRequest) -> ParentRegistrationResponse:
        """두 분 번호를 등록하고 새 번호마다 확인번호 문자 작업을 적재함(한 트랜잭션)."""
        phones = [p.phone_number for p in request.parents]
        violations = check_registration(phones, request.child_phone_number, request.child_phone_consent,
                                        request.parents_notified)
        if violations:
            raise invalid_input("입력을 확인해 주세요", [ErrorDetail(field=v.field, reason=v.reason) for v in violations])
        with self.ctx.uow.transaction():
            now, policy = self.ctx.clock.now(), self.ctx.policy()
            child = self.ctx.children.find_child_by_phone(request.child_phone_number)
            if child is None:
                child = Child(child_id=self.ctx.random.new_id(), phone_number=request.child_phone_number,
                              phone_consented_at=now, parents_notified_at=now)
                self.ctx.children.add_child(child)
            else:
                child.phone_consented_at, child.parents_notified_at = now, now
                self.ctx.children.update_child(child)
            results: list[ParentRegistrationResult] = []
            for entry in request.parents:
                masked = mask_phone(entry.phone_number)
                if is_already_registered(self.ctx.couples.find_person_by_phone(entry.phone_number)):
                    results.append(ParentRegistrationResult(phone_number_masked=masked, appellation=entry.appellation,
                                                            status="ALREADY_REGISTERED"))
                    continue
                person = Person(person_id=self.ctx.random.new_id(), registered_by_child_id=child.child_id,
                                phone_number=entry.phone_number, appellation=entry.appellation,
                                status=PersonStatus.AWAITING_SMS_CONFIRM, registered_at=now,
                                delete_scheduled_at=now + timedelta(days=policy.pending_delete_days))
                self.ctx.couples.add_person(person)
                code = self._issue_code(policy, CodePurpose.SMS_CONFIRM, entry.phone_number, person.person_id, None)
                self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.VERIFICATION_CODE,
                                            entry.phone_number, self._verification_text(child, code),
                                            person.person_id, secret_text=True))
                results.append(ParentRegistrationResult(phone_number_masked=masked, appellation=entry.appellation,
                                                        status="CODE_SENT"))
            raw_key, expires_at = issue_link_key(self.ctx, child.child_id, revoke_previous=True)
            self.ctx.audit(child.child_id, "CHILD", "PROXY_REGISTRATION_STARTED", child.child_id)
            return ParentRegistrationResponse(child_link_key=raw_key, child_link_key_expires_at=expires_at,
                                              results=results)

    # ---- 2. 확인번호 다시 보내기 · 3. 확인번호 넣기 ---------------------------------------------------------------

    def resend_verification(self, claims: TokenClaims, phone: str) -> ResendAcceptedResponse:
        """확인번호를 다시 보냄. 앞 번호는 폐기하고 하루 한도를 넘으면 429."""
        with self.ctx.uow.transaction():
            child, policy, now = self._child_of(claims), self.ctx.policy(), self.ctx.clock.now()
            person = self._person_of_child(child, phone)
            if person.status != PersonStatus.AWAITING_SMS_CONFIRM:
                raise conflict("ALREADY_CONFIRMED", "이미 문자 수신 확인을 마친 번호예요")
            remaining = self._check_resend_limit(policy, CodePurpose.SMS_CONFIRM, phone)
            self.ctx.codes.revoke_active(CodePurpose.SMS_CONFIRM, now, phone_number=phone)
            code = self._issue_code(policy, CodePurpose.SMS_CONFIRM, phone, person.person_id, None)
            self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.VERIFICATION_CODE, phone,
                                        self._verification_text(child, code), person.person_id, secret_text=True))
            return ResendAcceptedResponse(accepted=True, remaining_today=remaining)

    def confirm_verification(self, claims: TokenClaims, phone: str, entered: str) -> VerificationConfirmResponse:
        """확인번호를 확인함. 두 분 모두 확인되면 정보 준비 단계로 보냄('본인확인 완료' 문구는 쓰지 않음).

        틀린 횟수 · 잠금은 트랜잭션을 확정한 뒤 오류로 알림.
        """
        response: VerificationConfirmResponse | None = None
        with self.ctx.uow.transaction():
            child, policy, now = self._child_of(claims), self.ctx.policy(), self.ctx.clock.now()
            person = self._person_of_child(child, phone)
            code = self.ctx.codes.latest(CodePurpose.SMS_CONFIRM, phone_number=phone)
            if code is None:
                raise MemberError("CODE_MISMATCH", "확인번호를 다시 받아 주세요", 400, remaining_attempts=0)
            outcome = check_code(code, self.ctx.hasher.verify_secret(entered, code.code_hash), now,
                                 policy.sms_code_attempts)
            self.ctx.codes.update(code)
            if outcome == CodeCheck.OK:
                person.status = PersonStatus.SMS_CONFIRMED
                self.ctx.couples.update_person(person)
                pending = unconfirmed_people(self.ctx.couples.list_persons_by_child(child.child_id, unpaired_only=True))
                if pending:
                    response = VerificationConfirmResponse(
                        confirmed=True, next_step="WAIT_OTHER",
                        unconfirmed_numbers=[mask_phone(p.phone_number) for p in pending])
                else:
                    response = VerificationConfirmResponse(confirmed=True, next_step="PROFILE_SETUP")
        self._raise_for_outcome(outcome, code, policy.sms_code_attempts.max_failures)
        assert response is not None
        return response

    @staticmethod
    def _raise_for_outcome(outcome: CodeCheck, code: VerificationCode, max_failures: int) -> None:
        """번호 확인 결과가 실패면 알맞은 오류를 냄(틀린 횟수는 먼저 저장해 둠)."""
        if outcome == CodeCheck.OK:
            return
        if outcome in (CodeCheck.LOCKED, CodeCheck.LOCKED_NOW):
            raise locked(code.locked_until)
        if outcome == CodeCheck.MISMATCH:
            raise MemberError("CODE_MISMATCH", "번호가 맞지 않아요", 400,
                              remaining_attempts=remaining_attempts(code.failed_count, max_failures))
        raise MemberError("CODE_MISMATCH", "번호를 다시 받아 주세요", 400, remaining_attempts=0)

    # ---- 부부 정보 준비 -------------------------------------------------------------------------------------------

    def suggest_nickname(self, claims: TokenClaims) -> NicknameSuggestionResponse:
        """설정 표의 후보 중 하나를 부부 닉네임으로 추천함."""
        self._child_of(claims)
        return NicknameSuggestionResponse(suggested_nickname=self.ctx.random.choice(self.ctx.policy().nickname_candidates))

    def prepare_profile(self, claims: TokenClaims, request: CoupleProfileRequest) -> CoupleProfileResponse:
        """두 분 정보를 한 번에 준비함. 동의 전이라 E-1은 발행하지 않음(NFR-C07)."""
        phones = [p.phone_number for p in request.parents]
        if len(set(phones)) != len(phones):
            raise invalid_input("두 분 번호가 같아요", [ErrorDetail(field="parents", reason="번호 중복")])
        with self.ctx.uow.transaction():
            child, policy, now = self._child_of(claims), self.ctx.policy(), self.ctx.clock.now()
            people = self.ctx.couples.list_persons_by_child(child.child_id, unpaired_only=True)
            by_phone = {p.phone_number: p for p in people}
            if set(phones) != set(by_phone) or not both_confirmed(people, policy.couple_member_count):
                raise conflict("CONFIRMATION_INCOMPLETE", "두 분 모두 문자 수신 확인을 마쳐야 해요")
            couple = Couple(couple_id=self.ctx.random.new_id(), pseudonym_id=f"ps_{self.ctx.random.token_hex(12)}",
                            nickname=request.couple_nickname, region_code=request.region_code,
                            status=CoupleStatus.PROXY_REGISTERED, registered_by_child_id=child.child_id,
                            created_at=now)
            self.ctx.couples.add_couple(couple)
            texts = self.ctx.texts()
            child_label = child.appellation or texts.value("text.default_child_label")
            delete_at: datetime | None = None
            for entry in request.parents:
                person = by_phone[entry.phone_number]
                person.couple_id, person.age_band, person.walking_pace = couple.couple_id, entry.age_band, entry.walking_pace
                person.status = PersonStatus.PROXY_REGISTERED
                self.ctx.couples.update_person(person)
                delete_at = person.delete_scheduled_at if delete_at is None else min(delete_at, person.delete_scheduled_at or delete_at)
                self._enqueue_start_message(policy, person, child_label)
            guide = render(texts.template("CHILD_CONNECTION_GUIDE"), {"app_name": texts.value("text.app_name")})
            self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.CHILD_CONNECTION_GUIDE,
                                        child.phone_number, guide, None, secret_text=False))
            self.ctx.audit(child.child_id, "CHILD", "COUPLE_PROFILE_PREPARED", couple.couple_id)
            return CoupleProfileResponse(couple_status="PROXY_REGISTERED",
                                         delete_scheduled_at=delete_at or now + timedelta(days=policy.pending_delete_days))

    def _enqueue_start_message(self, policy: MemberPolicy, person: Person, child_label: str) -> None:
        """일회용 시작번호를 만들고 시작 문자 작업을 적재함(시작번호 원문은 보낸 뒤 지움)."""
        texts = self.ctx.texts()
        code = self._issue_code(policy, CodePurpose.START_CODE, person.phone_number, person.person_id, None)
        text = render(texts.template("START_MESSAGE"), {
            "app_name": texts.value("text.app_name"), "child_label": child_label,
            "install_url": texts.value("text.install_url"), "code": code,
        })
        self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), self.ctx.clock.now(), SmsKind.START_MESSAGE,
                                    person.phone_number, text, person.person_id, secret_text=True))

    # ---- 시작 문자 상태 · 다시 보내기 -----------------------------------------------------------------------------

    def _couple_people(self, child: Child) -> list[Person]:
        couple = self.ctx.couples.find_couple_by_child(child.child_id)
        if couple is None:
            raise not_found("준비한 부부 정보가 없어요")
        return self.ctx.couples.list_persons_by_couple(couple.couple_id)

    def start_message_status(self, claims: TokenClaims) -> StartMessageStatusResponse:
        """번호별 시작 문자 발송 상태(기록 없음 = 보내는 중)를 반환함."""
        with self.ctx.uow.transaction():
            items = []
            for person in self._couple_people(self._child_of(claims)):
                log = self.ctx.sms_logs.latest_for_person(person.person_id, SmsKind.START_MESSAGE)
                items.append(StartMessageStatusItem(phone_number_masked=mask_phone(person.phone_number),
                                                    appellation=person.appellation,
                                                    status=log.status if log else SmsDeliveryStatus.PENDING,
                                                    last_attempt_at=log.attempted_at if log else None))
            return StartMessageStatusResponse(items=items)

    def resend_start_message(self, claims: TokenClaims, phone: str) -> ResendAcceptedResponse:
        """시작 문자를 다시 보냄. 앞 시작번호는 폐기하고 하루 한도를 넘으면 429."""
        with self.ctx.uow.transaction():
            child, policy, now = self._child_of(claims), self.ctx.policy(), self.ctx.clock.now()
            people = {p.phone_number: p for p in self._couple_people(child)}
            person = people.get(phone)
            if person is None:
                raise not_found("준비한 부부 번호에서 찾지 못했어요")
            if person.first_started_at is not None:
                raise conflict("ALREADY_STARTED", "이미 앱을 시작하신 분이에요")
            remaining = self._check_resend_limit(policy, CodePurpose.START_CODE, phone)
            self.ctx.codes.revoke_active(CodePurpose.START_CODE, now, phone_number=phone)
            label = child.appellation or self.ctx.texts().value("text.default_child_label")
            self._enqueue_start_message(policy, person, label)
            return ResendAcceptedResponse(accepted=True, remaining_today=remaining)
