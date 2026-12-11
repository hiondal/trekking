"""MariaDB 확인번호 · 시작번호 저장소 어댑터(번호는 해시만 저장)."""
from datetime import datetime

from sqlalchemy import func, select, update

from app.application.ports import VerificationRepositoryPort
from app.domain.entities import VerificationCode
from app.domain.enums import CodePurpose
from app.infrastructure.database import DbSessionContext, affected_rows
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.orm_models import VerificationCodeRow


class MariaDbVerificationRepository(VerificationRepositoryPort):
    """VerificationRepositoryPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext, cipher: FieldCipher):
        self._context = context
        self._cipher = cipher

    def _code(self, row: VerificationCodeRow) -> VerificationCode:
        return VerificationCode(
            code_id=row.code_id, purpose=CodePurpose(row.purpose), phone_number=self._cipher.decrypt(row.phone_enc),
            code_hash=row.code_hash, issued_at=row.issued_at, expires_at=row.expires_at, person_id=row.person_id,
            child_id=row.child_id, failed_count=row.failed_count, locked_until=row.locked_until,
            used_at=row.used_at, revoked_at=row.revoked_at)

    def add(self, code: VerificationCode) -> None:
        """새 번호 기록을 추가함."""
        with self._context.session() as session:
            session.add(VerificationCodeRow(
                code_id=code.code_id, purpose=code.purpose.value, phone_enc=self._cipher.encrypt(code.phone_number),
                phone_hash=self._cipher.search_hash(code.phone_number), person_id=code.person_id,
                child_id=code.child_id, code_hash=code.code_hash, issued_at=code.issued_at,
                expires_at=code.expires_at, failed_count=code.failed_count, locked_until=code.locked_until,
                used_at=code.used_at, revoked_at=code.revoked_at))
            session.flush()

    def _target(self, statement, phone_number: str | None, child_id: str | None):  # noqa: ANN001, ANN202
        if child_id is not None:
            return statement.where(VerificationCodeRow.child_id == child_id)
        return statement.where(VerificationCodeRow.phone_hash == self._cipher.search_hash(phone_number or ""))

    def latest(self, purpose: CodePurpose, phone_number: str | None = None,
               child_id: str | None = None) -> VerificationCode | None:
        """폐기되지 않은 가장 최근 번호 기록을 행 잠금과 함께 반환함."""
        with self._context.session() as session:
            statement = select(VerificationCodeRow).where(VerificationCodeRow.purpose == purpose.value,
                                                          VerificationCodeRow.revoked_at.is_(None))
            row = session.execute(self._target(statement, phone_number, child_id)
                                  .order_by(VerificationCodeRow.issued_at.desc(), VerificationCodeRow.code_id)
                                  .limit(1).with_for_update()).scalar_one_or_none()
            return self._code(row) if row else None

    def update(self, code: VerificationCode) -> None:
        """틀린 횟수 · 잠김 · 사용 · 폐기 상태를 저장함."""
        with self._context.session() as session:
            row = session.get(VerificationCodeRow, code.code_id)
            if row is None:
                return
            row.failed_count, row.locked_until = code.failed_count, code.locked_until
            row.used_at, row.revoked_at = code.used_at, code.revoked_at
            session.flush()

    def revoke_active(self, purpose: CodePurpose, now: datetime, phone_number: str | None = None,
                      child_id: str | None = None) -> int:
        """미사용 번호에 폐기 시각을 적고 폐기 수를 반환함."""
        with self._context.session() as session:
            statement = update(VerificationCodeRow).where(
                VerificationCodeRow.purpose == purpose.value, VerificationCodeRow.revoked_at.is_(None),
                VerificationCodeRow.used_at.is_(None))
            result = session.execute(self._target(statement, phone_number, child_id).values(revoked_at=now))
            return int(affected_rows(result) or 0)

    def count_issued(self, purpose: CodePurpose, phone_number: str, since: datetime | None = None) -> int:
        """번호로 발급한 수(폐기분 포함)를 셈. since가 있으면 그 시각 이후만 셈."""
        with self._context.session() as session:
            statement = select(func.count()).select_from(VerificationCodeRow).where(
                VerificationCodeRow.purpose == purpose.value,
                VerificationCodeRow.phone_hash == self._cipher.search_hash(phone_number))
            if since is not None:
                statement = statement.where(VerificationCodeRow.issued_at >= since)
            return int(session.execute(statement).scalar_one())
