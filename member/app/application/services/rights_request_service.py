"""권리 요청 서비스: 부모님 접수(UFR-MEMB 권리 요청)와 운영자 목록 · 처리(AFR-MEMB-010)."""
from app.application.models.api import (
    RightsRequestListResponse,
    RightsRequestSubmitRequest,
    RightsRequestSubmitResponse,
    RightsRequestSummary,
    RightsResolutionRequest,
    RightsResolutionResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorDetail, conflict, forbidden, invalid_input, not_found, unauthorized
from app.application.services.context import MemberContext
from app.application.services.couple_query_service import CoupleQueryService
from app.application.services.outbox_factory import consent_withdrawn, sms_job
from app.application.services.person_removal import remove_person
from app.domain.entities import ConsentRecord, Person, RightsRequest
from app.domain.enums import (
    ConsentRecordKind,
    ConsentRecordStatus,
    ConsentType,
    OperatorRole,
    RightsRequestStatus,
    SmsKind,
)
from app.domain.message_rules import render
from app.domain.phone_rules import mask_phone
from app.domain.profile_rules import apply_person_corrections
from app.domain.rights_rules import (
    action_for,
    deadline_flag,
    due_date_of,
    format_request_id,
    request_id_prefix,
)
from app.domain.time_rules import local_date


class RightsRequestService:
    """권리 요청 접수 · 목록 · 처리. 처리 · 감사 기록 · 결과 문자 적재는 한 트랜잭션이고 사건 · 문자는 작업자가 나중에 보냄."""

    def __init__(self, ctx: MemberContext, couple_query: CoupleQueryService):
        self.ctx = ctx
        self.couple_query = couple_query

    # ---- 부모님 접수 ----------------------------------------------------------------------------------------------

    def submit(self, claims: TokenClaims, request: RightsRequestSubmitRequest) -> RightsRequestSubmitResponse:
        """권리 요청을 접수함. 처리 기한은 받은 날 + 설정 일수이며 처리는 운영자가 함."""
        with self.ctx.uow.transaction():
            person = self.ctx.couples.get_person(claims.subject)
            if person is None:
                raise unauthorized("UNAUTHORIZED", "다시 로그인해 주세요")
            policy, now = self.ctx.policy(), self.ctx.clock.now()
            today = local_date(now, policy.utc_offset_hours)
            prefix = request_id_prefix(today)
            stored = RightsRequest(
                request_id=format_request_id(prefix, self.ctx.rights.next_sequence(prefix)),
                person_id=person.person_id, couple_id=person.couple_id, requester_appellation=person.appellation,
                requester_phone_masked=mask_phone(person.phone_number), request_type=request.request_type,
                status=RightsRequestStatus.RECEIVED, received_at=now, due_date=due_date_of(today, policy.rights_due_days),
                memo=request.memo)
            self.ctx.rights.add(stored)
            self.ctx.audit(person.person_id, "PARENT", "RIGHTS_REQUEST_SUBMITTED", stored.request_id)
            return RightsRequestSubmitResponse(request_id=stored.request_id, received_at=now, due_date=stored.due_date)

    # ---- 운영자 ---------------------------------------------------------------------------------------------------

    @staticmethod
    def _require_handler(claims: TokenClaims) -> None:
        if OperatorRole.RIGHTS_HANDLER.value not in claims.roles:
            raise forbidden("권리 요청을 처리할 수 있는 운영자만 볼 수 있어요")

    def list_requests(self, claims: TokenClaims, status: RightsRequestStatus | None) -> RightsRequestListResponse:
        """권리 요청 목록과 기한 표시를 반환하고 운영자 열람 기록을 남김."""
        self._require_handler(claims)
        with self.ctx.uow.transaction():
            policy, now = self.ctx.policy(), self.ctx.clock.now()
            today = local_date(now, policy.utc_offset_hours)
            items = [RightsRequestSummary(
                request_id=r.request_id, request_type=r.request_type, requester_appellation=r.requester_appellation,
                requester_phone_masked=r.requester_phone_masked, memo=r.memo, received_at=r.received_at,
                due_date=r.due_date, status=r.status,
                deadline_flag=deadline_flag(local_date(r.received_at, policy.utc_offset_hours), r.due_date, today,
                                            policy.rights_imminent_days, r.status).value)  # type: ignore[arg-type]
                for r in self.ctx.rights.list(status)]
            self.ctx.audit(claims.subject, "OPERATOR", "RIGHTS_REQUESTS_VIEWED", "rights-requests")
            return RightsRequestListResponse(requests=items)

    def resolve(self, claims: TokenClaims, request_id: str, body: RightsResolutionRequest) -> RightsResolutionResponse:
        """처리 결과를 등록함. 종류별 처리(정정 · 동의 철회 · 삭제)를 한 뒤 완료 표시 · 감사 기록 · 결과 문자를 적재함."""
        self._require_handler(claims)
        if not body.identity_verified:
            raise invalid_input("본인 확인을 마친 뒤에 처리할 수 있어요",
                                [ErrorDetail(field="identity_verified", reason="본인 확인이 필요해요")])
        with self.ctx.uow.transaction():
            stored = self.ctx.rights.get(request_id, for_update=True)
            if stored is None:
                raise not_found("없는 권리 요청이에요")
            if stored.status == RightsRequestStatus.COMPLETED:
                raise conflict("REQUEST_ALREADY_RESOLVED", "이미 처리한 요청이에요")
            now = self.ctx.clock.now()
            person = self.ctx.couples.get_person(stored.person_id, for_update=True)
            phone = person.phone_number if person else None
            deleted = self._apply_action(claims, stored, person, body)
            stored.status, stored.resolved_at = RightsRequestStatus.COMPLETED, now
            stored.resolver_id, stored.resolution_note = claims.subject, body.resolution_note
            self.ctx.rights.update(stored)
            self.ctx.audit(claims.subject, "OPERATOR", "RIGHTS_REQUEST_RESOLVED", stored.request_id)
            if phone is not None:
                texts = self.ctx.texts()
                text = render(texts.template("RIGHTS_RESULT"), {"app_name": texts.value("text.app_name"),
                                                                "request_id": stored.request_id})
                self.ctx.outbox.add(sms_job(self.ctx.random.new_id(), now, SmsKind.RIGHTS_RESULT, phone, text,
                                            None if deleted else stored.person_id, secret_text=False))
            return RightsResolutionResponse(request_id=stored.request_id, status=stored.status, completed_at=now)

    def _apply_action(self, claims: TokenClaims, stored: RightsRequest, person: Person | None,
                      body: RightsResolutionRequest) -> bool:
        """요청 종류별 처리를 하고 사람 정보를 지웠으면 True를 반환함. 위치 · 확인자료 요청은 결과만 기록함."""
        action = action_for(stored.request_type)
        couple = self.ctx.couples.get_couple(stored.couple_id, for_update=True) if stored.couple_id else None
        if action.apply_correction and body.corrections is not None and person is not None and couple is not None:
            apply_person_corrections(person, body.corrections.age_band, body.corrections.walking_pace)
            if body.corrections.couple_nickname:
                couple.nickname = body.corrections.couple_nickname
            self.ctx.couples.update_person(person)
            couple.profile_version += 1
            self.ctx.couples.update_couple(couple)
            self.couple_query.enqueue_profile_changed(couple)
        if not action.withdraw_types:
            return False
        self._record_withdrawals(claims, stored, action.withdraw_types)
        if couple is not None and action.withdrawal_type is not None:
            couple.consent_version += 1
            self.ctx.couples.update_couple(couple)
            self.ctx.outbox.add(consent_withdrawn(self.ctx.random.new_id(), self.ctx.clock.now(), couple,
                                                  stored.person_id, action.withdrawal_type))
        if action.delete_person and person is not None:
            remove_person(self.ctx, person, claims.subject, "OPERATOR", stored.request_type.value)
            return True
        return False

    def _record_withdrawals(self, claims: TokenClaims, stored: RightsRequest,
                            types: tuple[ConsentType, ...]) -> None:
        """철회하는 동의 종류마다 철회 기록을 추가함(기록은 추가 전용이라 처리한 운영자를 함께 남김)."""
        now = self.ctx.clock.now()
        versions = {t.consent_type: t.version for t in self.ctx.consents.current_terms(list(types), now)}
        for consent_type in types:
            self.ctx.consents.add_record(ConsentRecord(
                record_id=self.ctx.random.new_id(), person_id=stored.person_id, kind=ConsentRecordKind.TERMS,
                status=ConsentRecordStatus.WITHDRAWN, recorded_at=now, recorded_by=f"OPERATOR:{claims.subject}",
                consent_type=consent_type, version=versions.get(consent_type)))
