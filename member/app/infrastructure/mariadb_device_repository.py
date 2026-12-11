"""MariaDB 기기 저장소 어댑터."""
from sqlalchemy import select

from app.application.ports import DeviceRepositoryPort
from app.domain.entities import Device
from app.domain.enums import DeviceStatus, Platform
from app.infrastructure.database import DbSessionContext
from app.infrastructure.orm_models import DeviceRow


class MariaDbDeviceRepository(DeviceRepositoryPort):
    """DeviceRepositoryPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext):
        self._context = context

    @staticmethod
    def _device(row: DeviceRow) -> Device:
        return Device(
            device_id=row.device_id, person_id=row.person_id, platform=Platform(row.platform),
            push_token=row.push_token, status=DeviceStatus(row.status), connected_at=row.connected_at,
            model=row.model, app_version=row.app_version, pin_hash=row.pin_hash,
            refresh_token_hash=row.refresh_token_hash, consecutive_failures=row.consecutive_failures,
            total_failures=row.total_failures, locked_until=row.locked_until, last_seen_at=row.last_seen_at)

    @staticmethod
    def _apply(row: DeviceRow, device: Device) -> None:
        row.status, row.pin_hash, row.refresh_token_hash = device.status.value, device.pin_hash, device.refresh_token_hash
        row.consecutive_failures, row.total_failures = device.consecutive_failures, device.total_failures
        row.locked_until, row.last_seen_at = device.locked_until, device.last_seen_at
        row.push_token, row.model, row.app_version = device.push_token, device.model, device.app_version

    def add(self, device: Device) -> None:
        """새 기기 행을 추가함."""
        with self._context.session() as session:
            row = DeviceRow(device_id=device.device_id, person_id=device.person_id, platform=device.platform.value,
                            connected_at=device.connected_at, push_token=device.push_token,
                            status=device.status.value)
            self._apply(row, device)
            session.add(row)
            session.flush()

    def get(self, device_id: str, for_update: bool = False) -> Device | None:
        """기기 1건을 조회함. for_update면 행을 잠금."""
        with self._context.session() as session:
            statement = select(DeviceRow).where(DeviceRow.device_id == device_id)
            row = session.execute(statement.with_for_update() if for_update else statement).scalar_one_or_none()
            return self._device(row) if row else None

    def list_by_persons(self, person_ids: list[str]) -> list[Device]:
        """사람들의 기기를 연결 시각 순으로 반환함."""
        if not person_ids:
            return []
        with self._context.session() as session:
            rows = session.execute(select(DeviceRow).where(DeviceRow.person_id.in_(person_ids))
                                   .order_by(DeviceRow.connected_at, DeviceRow.device_id)).scalars().all()
            return [self._device(r) for r in rows]

    def update(self, device: Device) -> None:
        """바뀐 기기 값을 저장함."""
        with self._context.session() as session:
            row = session.get(DeviceRow, device.device_id)
            if row is not None:
                self._apply(row, device)
                session.flush()
