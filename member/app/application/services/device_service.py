"""기기 서비스: 끊을 수 있는 휴대폰 보기 · 연결 끊기."""
from app.application.models.api import ConnectedDevice, DeviceDisconnectResponse, DisconnectableDeviceListResponse
from app.application.models.auth import TokenClaims
from app.application.models.common import forbidden, not_found, unauthorized
from app.application.services.context import MemberContext
from app.domain.access_rules import child_can_disconnect, parent_can_disconnect
from app.domain.entities import Device, Person
from app.domain.enums import ConnectionStatus, DeviceStatus, TokenKind


class DeviceService:
    """부부 · 연결 수락 자녀가 잃어버린 휴대폰 연결을 끊는 흐름(UFR-MEMB-060)."""

    def __init__(self, ctx: MemberContext):
        self.ctx = ctx

    def _candidate_people(self, claims: TokenClaims) -> list[Person]:
        if claims.kind == TokenKind.PARENT:
            me = self.ctx.couples.get_person(claims.subject)
            if me is None or me.couple_id is None:
                raise unauthorized("UNAUTHORIZED", "다시 로그인해 주세요")
            return [p for p in self.ctx.couples.list_persons_by_couple(me.couple_id) if p.person_id != me.person_id]
        accepted = self.ctx.children.list_connections(child_id=claims.subject, status=ConnectionStatus.ACCEPTED)
        people = [self.ctx.couples.get_person(c.parent_id) for c in accepted]
        return [p for p in people if p is not None]

    def list_disconnectable(self, claims: TokenClaims) -> DisconnectableDeviceListResponse:
        """부모님은 배우자 기기, 자녀는 연결을 수락한 부모님 기기만 봄."""
        with self.ctx.uow.transaction():
            people = {p.person_id: p for p in self._candidate_people(claims)}
            devices = [d for d in self.ctx.devices.list_by_persons(list(people)) if d.status == DeviceStatus.CONNECTED]
            return DisconnectableDeviceListResponse(devices=[self.view(d, people[d.person_id]) for d in devices])

    @staticmethod
    def view(device: Device, owner: Person) -> ConnectedDevice:
        """기기를 화면용 모양으로 바꿈."""
        return ConnectedDevice(device_id=device.device_id, owner_appellation=owner.appellation, model=device.model,
                               connected_at=device.connected_at, last_seen_at=device.last_seen_at)

    def disconnect(self, claims: TokenClaims, device_id: str) -> DeviceDisconnectResponse:
        """권한을 확인하고 기기를 끊음. 갱신 토큰 폐기 · 폐기 목록 등록 · 감사 기록을 한 트랜잭션으로 남김."""
        with self.ctx.uow.transaction():
            device = self.ctx.devices.get(device_id, for_update=True)
            if device is None:
                raise not_found("없는 기기예요")
            owner = self.ctx.couples.get_person(device.person_id)
            if owner is None:
                raise not_found("없는 기기예요")
            if claims.kind == TokenKind.PARENT:
                me = self.ctx.couples.get_person(claims.subject)
                allowed = me is not None and parent_can_disconnect(me, owner)
                role = "PARENT"
            else:
                allowed = child_can_disconnect(claims.subject, owner.person_id,
                                               self.ctx.children.list_connections(child_id=claims.subject))
                role = "CHILD"
            if not allowed:
                raise forbidden("이 휴대폰은 끊을 수 없어요")
            now = self.ctx.clock.now()
            if device.status != DeviceStatus.DISCONNECTED:
                device.status, device.refresh_token_hash = DeviceStatus.DISCONNECTED, None
                self.ctx.devices.update(device)
                self.ctx.revocations.revoke(device.device_id, now)
            self.ctx.audit(claims.subject, role, "DEVICE_DISCONNECTED", device.device_id)
            return DeviceDisconnectResponse(device_id=device.device_id, status="DISCONNECTED", revoked_at=now)
