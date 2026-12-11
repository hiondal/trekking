"""동의 서비스: 동의 화면 · 동의 제출(부모님 기기 연결 단계 토큰으로만 부름, 자녀 대신 동의 0건)."""
from app.application.models.api import (
    ConsentDocument,
    ConsentDocumentResponse,
    ConsentFormResponse,
    ConsentSubmitRequest,
    ConsentSubmitResponse,
    MyPreparedProfile,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorDetail, conflict, invalid_input, not_found, unauthorized
from app.application.services.context import MemberContext
from app.application.services.couple_query_service import CoupleQueryService
from app.application.services.person_removal import remove_person
from app.domain.entities import ConsentRecord, Device, Person
from app.domain.enums import (
    ConsentRecordKind,
    ConsentRecordStatus,
    ConsentType,
    CoupleStatus,
    DeviceStatus,
    PersonStatus,
)
from app.domain.profile_rules import apply_person_corrections


class ConsentService:
    """동의 화면 정보와 동의 · 본인 정보 확인 제출(UFR-MEMB-080)."""

    def __init__(self, ctx: MemberContext, couples: CoupleQueryService):
        self.ctx = ctx
        self.couple_query = couples

    def _load(self, claims: TokenClaims, lock: bool) -> tuple[Person, Device]:
        person = self.ctx.couples.get_person(claims.subject, for_update=lock)
        device = self.ctx.devices.get(claims.device_id or "", for_update=lock)
        if person is None or device is None or device.person_id != person.person_id:
            raise unauthorized("UNAUTHORIZED", "다시 연결해 주세요")
        if device.status == DeviceStatus.DISCONNECTED:
            raise unauthorized("DEVICE_DISCONNECTED", "연결이 끊긴 휴대폰이에요")
        return person, device

    def form(self, claims: TokenClaims) -> ConsentFormResponse:
        """필수 동의 판과 본인 준비 정보(배우자 정보 없음)를 반환하고 동의 전 체력 값 열람을 기록함."""
        with self.ctx.uow.transaction():
            person, _ = self._load(claims, lock=False)
            policy, texts = self.ctx.policy(), self.ctx.texts()
            terms = self.ctx.consents.current_terms([ConsentType(t) for t in policy.required_consent_types],
                                                    self.ctx.clock.now())
            couple = self.ctx.couples.get_couple(person.couple_id or "")
            if couple is None or person.age_band is None or person.walking_pace is None:
                raise conflict("PROFILE_NOT_READY", "자녀분이 준비한 정보가 아직 없어요")
            self.ctx.audit(person.person_id, "PARENT", "FITNESS_VIEWED_BEFORE_CONSENT", person.person_id)
            return ConsentFormResponse(
                consent_documents=[ConsentDocument(consent_type=t.consent_type, version=t.version, title=t.title,
                                                   summary=t.summary, document_url=t.document_url) for t in terms],
                my_profile=MyPreparedProfile(
                    appellation=person.appellation, couple_nickname=couple.nickname, age_band=person.age_band,
                    walking_pace=person.walking_pace,
                    walking_pace_description=texts.value(f"walking_pace.description.{person.walking_pace.value}")),
            )

    def current_document(self, consent_type: str) -> ConsentDocumentResponse:
        """동의 종류의 현재 판(effective_at이 지금 이전인 것 중 최신)을 반환함. 동의 기록은 하지 않음.

        예외: 모르는 종류이거나 현재 판이 없으면 404.
        """
        try:
            kind = ConsentType(consent_type)
        except ValueError:
            raise not_found("없는 동의 종류예요") from None
        with self.ctx.uow.transaction():
            terms = self.ctx.consents.current_terms([kind], self.ctx.clock.now())
        if not terms:
            raise not_found("지금 받는 동의 문서가 없어요")
        t = terms[0]
        return ConsentDocumentResponse(consent_type=t.consent_type, version=t.version, title=t.title,
                                       summary=t.summary, document_url=t.document_url, effective_at=t.effective_at)

    def submit(self, claims: TokenClaims, request: ConsentSubmitRequest) -> ConsentSubmitResponse:
        """동의 · 본인 정보 확인을 기록함. 거부면 임시 정보를 즉시 지우고, 동의면 E-1을 적재함(한 트랜잭션)."""
        with self.ctx.uow.transaction():
            person, device = self._load(claims, lock=True)
            if device.status != DeviceStatus.AWAITING_CONSENT or person.status == PersonStatus.CONSENTED:
                raise conflict("ALREADY_CONSENTED", "이미 동의를 마쳤어요")
            if request.decision == "DECLINE":
                remove_person(self.ctx, person, person.person_id, "PARENT", "동의 거부")
                return ConsentSubmitResponse(result="DELETED", next_step="START_OVER")
            records = self._validated_records(person, request)
            couple = self.ctx.couples.get_couple(person.couple_id or "", for_update=True)
            if couple is None:
                raise conflict("PROFILE_NOT_READY", "자녀분이 준비한 정보가 아직 없어요")
            for record in records:
                self.ctx.consents.add_record(record)
            if request.profile_confirmation == "CORRECT" and request.corrections is not None:
                apply_person_corrections(person, request.corrections.age_band, request.corrections.walking_pace)
                if request.corrections.couple_nickname:
                    couple.nickname = request.corrections.couple_nickname
            now = self.ctx.clock.now()
            person.status, person.consented_at, person.delete_scheduled_at = PersonStatus.CONSENTED, now, None
            self.ctx.couples.update_person(person)
            device.status = DeviceStatus.AWAITING_PIN
            self.ctx.devices.update(device)
            couple.status = CoupleStatus.ACTIVE
            couple.consent_version += 1
            couple.profile_version += 1
            self.ctx.couples.update_couple(couple)
            self.couple_query.enqueue_profile_changed(couple)
            self.ctx.audit(person.person_id, "PARENT", "CONSENT_GIVEN", person.person_id)
            return ConsentSubmitResponse(result="CONSENTED", next_step="PIN_SETUP")

    def _validated_records(self, person: Person, request: ConsentSubmitRequest) -> list[ConsentRecord]:
        """필수 동의가 모두 현재 판으로 '동의'인지 확인하고 기록 목록을 만듦(위치 동의는 여기서 받지 않음)."""
        policy, now = self.ctx.policy(), self.ctx.clock.now()
        allowed = set(policy.required_consent_types) | set(policy.optional_consent_types)
        current = {t.consent_type.value: t.version for t in self.ctx.consents.current_terms(
            [ConsentType(t) for t in allowed], now)}
        details: list[ErrorDetail] = []
        given = {item.consent_type.value: item for item in request.consents}
        for item in request.consents:
            if item.consent_type.value not in allowed:
                details.append(ErrorDetail(field="consents", reason=f"{item.consent_type.value}는 여기서 받지 않아요"))
            elif current.get(item.consent_type.value) != item.version:
                details.append(ErrorDetail(field="consents", reason=f"{item.consent_type.value} 판이 맞지 않아요"))
        for required in policy.required_consent_types:
            if required not in given or not given[required].agreed:
                details.append(ErrorDetail(field="consents", reason=f"{required} 동의가 필요해요"))
        if request.profile_confirmation is None:
            details.append(ErrorDetail(field="profile_confirmation", reason="본인 정보 확인이 필요해요"))
        if details:
            raise invalid_input("동의 내용을 확인해 주세요", details)
        return [ConsentRecord(record_id=self.ctx.random.new_id(), person_id=person.person_id,
                              kind=ConsentRecordKind.TERMS,
                              status=ConsentRecordStatus.AGREED, recorded_at=now,
                              recorded_by=f"SELF:{person.person_id}", consent_type=item.consent_type,
                              version=item.version)
                for item in request.consents if item.agreed]
