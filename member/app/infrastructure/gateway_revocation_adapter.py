"""기기 폐기 목록 어댑터. 로컬은 기기 표의 DISCONNECTED 상태가 폐기 목록임(운영은 Gateway 공유 목록으로 교체)."""
from datetime import datetime

from sqlalchemy import select, update

from app.application.ports import RevocationListPort
from app.domain.enums import DeviceStatus
from app.infrastructure.database import DbSessionContext
from app.infrastructure.orm_models import DeviceRow


class GatewayRevocationAdapter(RevocationListPort):
    """RevocationListPort를 기기 표로 구현함. 폐기된 기기의 토큰은 인증 의존성이 기기 상태를 다시 보며 거부함."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    def revoke(self, device_id: str, revoked_at: datetime) -> None:
        """기기를 DISCONNECTED로 표시하고 갱신 토큰 해시를 지움(이미 지워진 기기면 아무 일도 안 함)."""
        with self._context.session() as session:
            session.execute(update(DeviceRow).where(DeviceRow.device_id == device_id,
                                                    DeviceRow.status != DeviceStatus.DISCONNECTED.value)
                            .values(status=DeviceStatus.DISCONNECTED.value, refresh_token_hash=None))

    def is_revoked(self, device_id: str) -> bool:
        """기기가 없거나 끊겼으면 True."""
        with self._context.session() as session:
            status = session.execute(select(DeviceRow.status).where(DeviceRow.device_id == device_id)
                                     ).scalar_one_or_none()
            return status is None or status == DeviceStatus.DISCONNECTED.value
