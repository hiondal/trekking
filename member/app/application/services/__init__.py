"""회원 서비스 비즈니스 흐름 패키지와 서비스 묶음."""
from dataclasses import dataclass

from app.application.ports import HealthProbePort, QueueSubscriberPort
from app.application.services.auth_service import AuthService
from app.application.services.child_link_service import ChildLinkService
from app.application.services.consent_service import ConsentService
from app.application.services.couple_query_service import CoupleQueryService
from app.application.services.couple_service import CoupleService
from app.application.services.device_service import DeviceService
from app.application.services.event_relay_service import EventRelayService
from app.application.services.finish_notice_service import FinishNoticeService
from app.application.services.my_info_service import MyInfoService
from app.application.services.pending_cleanup_service import PendingCleanupService
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.application.services.rights_request_service import RightsRequestService
from app.application.services.sharing_service import SharingService
from app.application.services.signup_service import SignupService
from app.application.services.sms_service import SmsService


@dataclass(frozen=True)
class MemberServices:
    """회원 서비스 유스케이스 묶음. bootstrap이 포트 구현체를 넣어 조립하고 presentation이 경로에서 꺼내 씀."""

    signup: SignupService
    auth: AuthService
    consent: ConsentService
    couple: CoupleService
    couple_query: CoupleQueryService
    device: DeviceService
    child_link: ChildLinkService
    sharing: SharingService
    my_info: MyInfoService
    rights: RightsRequestService
    sms: SmsService
    event_relay: EventRelayService
    finish_notice: FinishNoticeService
    pending_cleanup: PendingCleanupService
    retention: RetentionCleanupService
    health: HealthProbePort
    queue: QueueSubscriberPort
