"""MariaDB 자녀 · 링크 열쇠 · 연결 요청 · 공개 설정 저장소 어댑터."""
from datetime import datetime

from sqlalchemy import select, update

from app.application.ports import ChildRepositoryPort
from app.domain.entities import Child, ChildConnection, ChildLinkKey, VisibilitySetting
from app.domain.enums import ConnectionStatus, VisibilityItem
from app.infrastructure.database import DbSessionContext, affected_rows
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.orm_models import (
    ChildConnectionRow,
    ChildLinkKeyRow,
    ChildRow,
    VisibilitySettingRow,
)


class MariaDbChildRepository(ChildRepositoryPort):
    """ChildRepositoryPort를 SQLAlchemy 세션으로 구현함. 전화번호 · 이름은 암호화해 저장함."""

    def __init__(self, context: DbSessionContext, cipher: FieldCipher):
        self._context = context
        self._cipher = cipher

    # ---- 자녀 ----------------------------------------------------------------------------------------------------

    def _child(self, row: ChildRow) -> Child:
        return Child(child_id=row.child_id, phone_number=self._cipher.decrypt(row.phone_enc),
                     phone_consented_at=row.phone_consented_at, parents_notified_at=row.parents_notified_at,
                     name=self._cipher.decrypt(row.name_enc) if row.name_enc else None,
                     appellation=row.appellation)

    def add_child(self, child: Child) -> None:
        """새 자녀 행을 추가함."""
        with self._context.session() as session:
            session.add(ChildRow(child_id=child.child_id, phone_enc=self._cipher.encrypt(child.phone_number),
                                 phone_hash=self._cipher.search_hash(child.phone_number),
                                 phone_consented_at=child.phone_consented_at,
                                 parents_notified_at=child.parents_notified_at,
                                 name_enc=self._cipher.encrypt(child.name) if child.name else None,
                                 appellation=child.appellation))
            session.flush()

    def get_child(self, child_id: str) -> Child | None:
        """자녀 1건을 조회함."""
        with self._context.session() as session:
            row = session.get(ChildRow, child_id)
            return self._child(row) if row else None

    def find_child_by_phone(self, phone_number: str) -> Child | None:
        """검색 해시로 자녀를 찾음."""
        with self._context.session() as session:
            row = session.execute(select(ChildRow).where(
                ChildRow.phone_hash == self._cipher.search_hash(phone_number))).scalar_one_or_none()
            return self._child(row) if row else None

    def update_child(self, child: Child) -> None:
        """바뀐 자녀 값을 저장함."""
        with self._context.session() as session:
            row = session.get(ChildRow, child.child_id)
            if row is None:
                return
            row.phone_consented_at, row.parents_notified_at = child.phone_consented_at, child.parents_notified_at
            row.name_enc = self._cipher.encrypt(child.name) if child.name else None
            row.appellation = child.appellation
            session.flush()

    # ---- 링크 열쇠 -----------------------------------------------------------------------------------------------

    @staticmethod
    def _key(row: ChildLinkKeyRow) -> ChildLinkKey:
        return ChildLinkKey(key_id=row.key_id, child_id=row.child_id, key_hash=row.key_hash,
                            scopes=list(row.scopes), expires_at=row.expires_at,
                            first_device_marker=row.first_device_marker,
                            verified_device_markers=list(row.verified_device_markers), revoked_at=row.revoked_at)

    def add_link_key(self, key: ChildLinkKey) -> None:
        """링크 열쇠 기록(해시만)을 추가함."""
        with self._context.session() as session:
            session.add(ChildLinkKeyRow(key_id=key.key_id, child_id=key.child_id, key_hash=key.key_hash,
                                        scopes=key.scopes, first_device_marker=key.first_device_marker,
                                        verified_device_markers=key.verified_device_markers,
                                        expires_at=key.expires_at, revoked_at=key.revoked_at))
            session.flush()

    def get_link_key(self, key_id: str) -> ChildLinkKey | None:
        """열쇠 기록 1건을 조회함."""
        with self._context.session() as session:
            row = session.get(ChildLinkKeyRow, key_id)
            return self._key(row) if row else None

    def update_link_key(self, key: ChildLinkKey) -> None:
        """바뀐 열쇠 기록(처음 연 기기 · 재확인 기기)을 저장함."""
        with self._context.session() as session:
            row = session.get(ChildLinkKeyRow, key.key_id)
            if row is None:
                return
            row.first_device_marker = key.first_device_marker
            row.verified_device_markers = list(key.verified_device_markers)  # JSON 칸은 새 리스트로 바꿔야 변경 감지됨
            row.revoked_at = key.revoked_at
            session.flush()

    def revoke_link_keys(self, child_id: str, now: datetime) -> int:
        """자녀의 유효 열쇠에 폐기 시각을 적고 폐기 수를 반환함."""
        with self._context.session() as session:
            result = session.execute(update(ChildLinkKeyRow).where(
                ChildLinkKeyRow.child_id == child_id, ChildLinkKeyRow.revoked_at.is_(None))
                .values(revoked_at=now))
            return int(affected_rows(result) or 0)

    # ---- 연결 요청 -----------------------------------------------------------------------------------------------

    def _connection(self, row: ChildConnectionRow) -> ChildConnection:
        return ChildConnection(
            request_id=row.request_id, child_id=row.child_id, parent_id=row.parent_id,
            parent_appellation=row.parent_appellation, child_name=self._cipher.decrypt(row.child_name_enc),
            child_appellation=row.child_appellation, status=ConnectionStatus(row.status),
            requested_at=row.requested_at, responded_at=row.responded_at)

    def add_connection(self, connection: ChildConnection) -> None:
        """새 연결 요청을 추가함. 같은 자녀 → 부모님 진행 중 요청이 있으면 IntegrityError."""
        with self._context.session() as session:
            session.add(ChildConnectionRow(
                request_id=connection.request_id, child_id=connection.child_id, parent_id=connection.parent_id,
                parent_appellation=connection.parent_appellation,
                child_name_enc=self._cipher.encrypt(connection.child_name),
                child_appellation=connection.child_appellation, status=connection.status.value,
                requested_at=connection.requested_at, responded_at=connection.responded_at))
            session.flush()

    def get_connection(self, request_id: str, for_update: bool = False) -> ChildConnection | None:
        """연결 요청 1건을 조회함. for_update면 행을 잠금."""
        with self._context.session() as session:
            statement = select(ChildConnectionRow).where(ChildConnectionRow.request_id == request_id)
            row = session.execute(statement.with_for_update() if for_update else statement).scalar_one_or_none()
            return self._connection(row) if row else None

    def update_connection(self, connection: ChildConnection) -> None:
        """바뀐 연결 요청을 저장함."""
        with self._context.session() as session:
            row = session.get(ChildConnectionRow, connection.request_id)
            if row is None:
                return
            row.status, row.responded_at = connection.status.value, connection.responded_at
            row.requested_at = connection.requested_at
            row.child_name_enc = self._cipher.encrypt(connection.child_name)
            row.child_appellation = connection.child_appellation
            session.flush()

    def list_connections(self, child_id: str | None = None, parent_ids: list[str] | None = None,
                         status: ConnectionStatus | None = None) -> list[ChildConnection]:
        """조건에 맞는 연결 요청을 요청 시각 순으로 반환함."""
        if parent_ids is not None and not parent_ids:
            return []
        with self._context.session() as session:
            statement = select(ChildConnectionRow)
            if child_id is not None:
                statement = statement.where(ChildConnectionRow.child_id == child_id)
            if parent_ids is not None:
                statement = statement.where(ChildConnectionRow.parent_id.in_(parent_ids))
            if status is not None:
                statement = statement.where(ChildConnectionRow.status == status.value)
            rows = session.execute(statement.order_by(ChildConnectionRow.requested_at,
                                                      ChildConnectionRow.request_id)).scalars().all()
            return [self._connection(r) for r in rows]

    # ---- 공개 설정 -----------------------------------------------------------------------------------------------

    @staticmethod
    def _visibility(row: VisibilitySettingRow) -> VisibilitySetting:
        return VisibilitySetting(parent_id=row.parent_id, child_id=row.child_id,
                                 enabled_items=[VisibilityItem(i) for i in row.enabled_items],
                                 updated_at=row.updated_at)

    def get_visibility(self, parent_id: str, child_id: str) -> VisibilitySetting | None:
        """부모님 · 자녀 한 쌍의 공개 설정을 조회함."""
        with self._context.session() as session:
            row = session.get(VisibilitySettingRow, (parent_id, child_id))
            return self._visibility(row) if row else None

    def save_visibility(self, setting: VisibilitySetting) -> None:
        """공개 설정을 추가하거나 갱신함."""
        with self._context.session() as session:
            row = session.get(VisibilitySettingRow, (setting.parent_id, setting.child_id))
            items = [i.value for i in setting.enabled_items]
            if row is None:
                session.add(VisibilitySettingRow(parent_id=setting.parent_id, child_id=setting.child_id,
                                                 enabled_items=items, updated_at=setting.updated_at))
            else:
                row.enabled_items, row.updated_at = items, setting.updated_at
            session.flush()

    def list_visibility(self, parent_ids: list[str]) -> list[VisibilitySetting]:
        """부모님 번호들의 공개 설정을 반환함."""
        if not parent_ids:
            return []
        with self._context.session() as session:
            rows = session.execute(select(VisibilitySettingRow).where(
                VisibilitySettingRow.parent_id.in_(parent_ids))).scalars().all()
            return [self._visibility(r) for r in rows]
