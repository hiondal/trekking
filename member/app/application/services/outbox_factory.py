"""아웃박스 기록 만들기: 서비스 간 사건(E-1 · E-2) · 측정 사건 · 문자 작업."""
from datetime import datetime

from app.application.models.messaging import OutboxChannel, OutboxRecord
from app.domain.entities import Couple
from app.domain.enums import SmsKind, WithdrawalType
from app.domain.walking_condition_rules import WalkingCondition

SMS_EVENT_TYPES: dict[SmsKind, str] = {
    SmsKind.VERIFICATION_CODE: "VerificationCodeSms",
    SmsKind.START_MESSAGE: "StartMessageSms",
    SmsKind.CHILD_CONNECTION_GUIDE: "ChildConnectionGuideSms",
    SmsKind.CONNECTION_RESULT: "ConnectionResultSms",
    SmsKind.LINK_REISSUE: "LinkReissueSms",
    SmsKind.PARENT_STARTED: "ParentStartedSms",
    SmsKind.DAY6_NOTICE: "Day6NoticeSms",
    SmsKind.RIGHTS_RESULT: "RightsResultSms",
    SmsKind.FINISH_NOTICE: "FinishNoticeSms",
}
SMS_KINDS_BY_EVENT: dict[str, SmsKind] = {value: key for key, value in SMS_EVENT_TYPES.items()}
COUPLE_PROFILE_CHANGED = "CoupleProfileChanged"
COUPLE_CONSENT_WITHDRAWN = "CoupleConsentWithdrawn"
FIRST_LOGIN_COMPLETED = "FirstLoginCompleted"


def sms_job(event_id: str, now: datetime, kind: SmsKind, to_phone: str, text: str, person_id: str | None,
            secret_text: bool) -> OutboxRecord:
    """문자 작업을 만듦. 받는 번호는 늘 암호화하고, 번호 · 열쇠가 든 문구도 암호화함."""
    sealed = ("to_phone", "text") if secret_text else ("to_phone",)
    payload = {"kind": kind.value, "to_phone": to_phone, "text": text, "person_id": person_id}
    return OutboxRecord(event_id=event_id, event_type=SMS_EVENT_TYPES[kind], occurred_at=now,
                        channel=OutboxChannel.DELIVERY_JOB, payload=payload, sealed_fields=sealed)


def profile_changed(event_id: str, now: datetime, couple: Couple, condition: WalkingCondition) -> OutboxRecord:
    """E-1 CoupleProfileChanged(이름 · 전화번호 · 호칭 없음)를 만듦."""
    payload = {
        "pseudonym_id": couple.pseudonym_id,
        "consent_status": condition.consent_status.value,
        "weaker_fitness_level": condition.weaker_fitness_level.value if condition.weaker_fitness_level else None,
        "age_band": condition.age_band.value if condition.age_band else None,
        "region_code": couple.region_code,
        "consent_version": couple.consent_version,
        "profile_version": couple.profile_version,
    }
    return OutboxRecord(event_id=event_id, event_type=COUPLE_PROFILE_CHANGED, occurred_at=now,
                        channel=OutboxChannel.SERVICE_EVENT, payload=payload)


def consent_withdrawn(event_id: str, now: datetime, couple: Couple, target_person_id: str | None,
                      withdrawal_type: WithdrawalType) -> OutboxRecord:
    """E-2 CoupleConsentWithdrawn을 만듦."""
    payload = {
        "couple_id": couple.couple_id,
        "pseudonym_id": couple.pseudonym_id,
        "target_person_id": target_person_id,
        "withdrawal_type": withdrawal_type.value,
        "consent_version": couple.consent_version,
    }
    return OutboxRecord(event_id=event_id, event_type=COUPLE_CONSENT_WITHDRAWN, occurred_at=now,
                        channel=OutboxChannel.SERVICE_EVENT, payload=payload)


def first_login_completed(event_id: str, now: datetime, pseudonym_id: str) -> OutboxRecord:
    """측정 사건 '첫 로그인 완료'(NFR-U07)를 만듦. 사람 식별 정보 없이 가명 번호만 실음."""
    return OutboxRecord(event_id=event_id, event_type=FIRST_LOGIN_COMPLETED, occurred_at=now,
                        channel=OutboxChannel.INNER_EVENT, payload={"pseudonym_id": pseudonym_id})
