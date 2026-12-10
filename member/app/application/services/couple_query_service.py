"""부부 조회 서비스: 걷기 조건(S-1) · 알림 대상(S-3) · E-1 적재."""
from app.application.models.api import (
    ChildVisibilityGrant,
    MemberNotificationTarget,
    NotificationTargetResponse,
    PushTarget,
    WalkingConditionResponse,
)
from app.application.models.common import not_found
from app.application.services.context import MemberContext
from app.application.services.outbox_factory import profile_changed
from app.domain.entities import Couple, Person
from app.domain.enums import (
    ConnectionStatus,
    ConsentRecordStatus,
    ConsentType,
    CoupleConsentStatus,
    DeviceStatus,
    PersonStatus,
)
from app.domain.walking_condition_rules import WalkingCondition, build_condition


class CoupleQueryService:
    """부부 걷기 조건 · 알림 대상 조회와 E-1 적재를 맡음."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def consented_people(self, people: list[Person]) -> list[Person]:
        """동의를 마치고 체력 정보 동의가 살아 있는 분만 고름."""
        return [p for p in people if p.status == PersonStatus.CONSENTED
                and self.ctx.consents.latest_status(p.person_id, ConsentType.FITNESS_INFO)
                == ConsentRecordStatus.AGREED]

    def condition_of(self, couple: Couple) -> WalkingCondition:
        """부부 걷기 조건을 계산함."""
        people = self.ctx.couples.list_persons_by_couple(couple.couple_id)
        return build_condition(self.consented_people(people), self.ctx.policy().couple_member_count)

    def enqueue_profile_changed(self, couple: Couple) -> bool:
        """동의한 분이 있으면 E-1을 아웃박스에 적재하고 True를 반환함(동의 전에는 발행하지 않음)."""
        condition = self.condition_of(couple)
        if condition.consent_status == CoupleConsentStatus.NONE:
            return False
        self.ctx.outbox.add(profile_changed(self.ctx.random.new_id(), self.ctx.clock.now(), couple, condition))
        return True

    def walking_conditions(self, couple_id: str) -> WalkingConditionResponse:
        """S-1: 부부 걷기 조건을 반환함(이름 · 전화번호 · 사람별 체력 없음)."""
        with self.ctx.uow.transaction():
            couple = self.ctx.couples.get_couple(couple_id)
            if couple is None:
                raise not_found("부부를 찾지 못했어요")
            condition = self.condition_of(couple)
            return WalkingConditionResponse(
                pseudonym_id=couple.pseudonym_id,
                consent_status=condition.consent_status,
                weaker_fitness_level=condition.weaker_fitness_level,
                age_band=condition.age_band,
                region_code=couple.region_code,
                profile_version=couple.profile_version,
            )

    def notification_targets(self, couple_id: str) -> NotificationTargetResponse:
        """S-3: 연결된 기기 알림 주소와 수락한 자녀 공개 설정(자녀 내부 번호만)을 반환함."""
        with self.ctx.uow.transaction():
            couple = self.ctx.couples.get_couple(couple_id)
            if couple is None:
                raise not_found("부부를 찾지 못했어요")
            people = self.ctx.couples.list_persons_by_couple(couple_id)
            person_ids = [p.person_id for p in people]
            devices = self.ctx.devices.list_by_persons(person_ids)
            accepted = self.ctx.children.list_connections(parent_ids=person_ids, status=ConnectionStatus.ACCEPTED)
            settings = {(s.parent_id, s.child_id): s for s in self.ctx.children.list_visibility(person_ids)}
            members = []
            for person in people:
                grants = []
                for conn in accepted:
                    if conn.parent_id == person.person_id:
                        setting = settings.get((person.person_id, conn.child_id))
                        grants.append(ChildVisibilityGrant(child_id=conn.child_id,
                                                           enabled_items=setting.enabled_items if setting else []))
                pushes = [PushTarget(device_id=d.device_id, platform=d.platform, push_token=d.push_token)
                          for d in devices if d.person_id == person.person_id and d.status == DeviceStatus.CONNECTED]
                members.append(MemberNotificationTarget(person_id=person.person_id, devices=pushes,
                                                        child_visibility=grants))
            return NotificationTargetResponse(pseudonym_id=couple.pseudonym_id, members=members)
