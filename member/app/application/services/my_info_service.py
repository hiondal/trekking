"""내 정보 서비스: 내 정보 보기(UFR-MEMB-130)."""
from app.application.models.api import ConsentHistoryItem, MyInfoResponse
from app.application.models.auth import TokenClaims
from app.application.models.common import unauthorized
from app.application.services.context import MemberContext
from app.application.services.device_service import DeviceService
from app.domain.enums import ConsentRecordKind, DeviceStatus


class MyInfoService:
    """본인 정보 열람(배우자 정보 · 체력 코드 · 전화번호 원문 없음, 열람 기록 남김)."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def my_info(self, claims: TokenClaims) -> MyInfoResponse:
        """호칭 · 연령대 · 걸음 빠르기 표현 · 연결된 휴대폰 · 동의 내역을 반환함."""
        with self.ctx.uow.transaction():
            me = self.ctx.couples.get_person(claims.subject)
            if me is None:
                raise unauthorized("UNAUTHORIZED", "다시 로그인해 주세요")
            texts = self.ctx.texts()
            description = texts.value(f"walking_pace.description.{me.walking_pace.value}") if me.walking_pace else \
                texts.value("walking_pace.description.UNKNOWN")
            devices = [DeviceService.view(d, me) for d in self.ctx.devices.list_by_persons([me.person_id])
                       if d.status == DeviceStatus.CONNECTED]
            consents = [ConsentHistoryItem(consent_type=r.consent_type, version=r.version or "",
                                           status=r.status.value, changed_at=r.recorded_at)  # type: ignore[arg-type]
                        for r in self.ctx.consents.list_records(me.person_id, ConsentRecordKind.TERMS)
                        if r.consent_type is not None]
            self.ctx.audit(me.person_id, "PARENT", "MY_INFO_VIEWED", me.person_id)
            return MyInfoResponse(appellation=me.appellation, age_band=me.age_band,
                                  walking_pace_description=description, devices=devices, consents=consents)
