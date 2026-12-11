"""MariaDB 부부 · 사람 저장소 어댑터. 전화번호 · 연령대 · 걸음 빠르기는 이곳에서 암호화함."""
from datetime import datetime

from sqlalchemy import delete, select

from app.application.ports import CoupleRepositoryPort
from app.domain.entities import Couple, Person
from app.domain.enums import AgeBand, CoupleStatus, PersonStatus, WalkingPaceOption
from app.infrastructure.database import DbSessionContext
from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.orm_models import CoupleRow, PersonRow


class MariaDbCoupleRepository(CoupleRepositoryPort):
    """CoupleRepositoryPort를 SQLAlchemy 세션으로 구현함."""

    def __init__(self, context: DbSessionContext, cipher: FieldCipher):
        self._context = context
        self._cipher = cipher

    # ---- 부부 ----------------------------------------------------------------------------------------------------

    @staticmethod
    def _couple(row: CoupleRow) -> Couple:
        return Couple(couple_id=row.couple_id, pseudonym_id=row.pseudonym_id, nickname=row.nickname,
                      region_code=row.region_code, status=CoupleStatus(row.status),
                      registered_by_child_id=row.registered_by_child_id, created_at=row.created_at,
                      profile_version=row.profile_version, consent_version=row.consent_version)

    def add_couple(self, couple: Couple) -> None:
        """새 부부 행을 추가함. 가명 번호가 겹치면 IntegrityError."""
        with self._context.session() as session:
            session.add(CoupleRow(couple_id=couple.couple_id, pseudonym_id=couple.pseudonym_id,
                                  nickname=couple.nickname, region_code=couple.region_code,
                                  status=couple.status.value, profile_version=couple.profile_version,
                                  consent_version=couple.consent_version,
                                  registered_by_child_id=couple.registered_by_child_id,
                                  created_at=couple.created_at))
            session.flush()

    def get_couple(self, couple_id: str, for_update: bool = False) -> Couple | None:
        """부부 1건을 조회함. for_update면 행을 잠금."""
        with self._context.session() as session:
            statement = select(CoupleRow).where(CoupleRow.couple_id == couple_id)
            row = session.execute(statement.with_for_update() if for_update else statement).scalar_one_or_none()
            return self._couple(row) if row else None

    def find_couple_by_child(self, child_id: str) -> Couple | None:
        """자녀가 대리등록한 가장 최근 부부를 반환함."""
        with self._context.session() as session:
            row = session.execute(select(CoupleRow).where(CoupleRow.registered_by_child_id == child_id)
                                  .order_by(CoupleRow.created_at.desc()).limit(1)).scalar_one_or_none()
            return self._couple(row) if row else None

    def update_couple(self, couple: Couple) -> None:
        """바뀐 부부 값을 저장함."""
        with self._context.session() as session:
            row = session.get(CoupleRow, couple.couple_id)
            if row is None:
                return
            row.nickname, row.region_code, row.status = couple.nickname, couple.region_code, couple.status.value
            row.profile_version, row.consent_version = couple.profile_version, couple.consent_version
            session.flush()

    def delete_couple(self, couple_id: str) -> None:
        """부부 행을 삭제함."""
        with self._context.session() as session:
            session.execute(delete(CoupleRow).where(CoupleRow.couple_id == couple_id))

    # ---- 사람 ----------------------------------------------------------------------------------------------------

    def _person(self, row: PersonRow) -> Person:
        return Person(
            person_id=row.person_id, registered_by_child_id=row.registered_by_child_id,
            phone_number=self._cipher.decrypt(row.phone_enc), appellation=row.appellation,
            status=PersonStatus(row.status), registered_at=row.registered_at, couple_id=row.couple_id,
            age_band=AgeBand(self._cipher.decrypt(row.age_band_enc)) if row.age_band_enc else None,
            walking_pace=WalkingPaceOption(self._cipher.decrypt(row.walking_pace_enc))
            if row.walking_pace_enc else None,
            delete_scheduled_at=row.delete_scheduled_at, consented_at=row.consented_at,
            first_started_at=row.first_started_at, day6_notice_sent_at=row.day6_notice_sent_at)

    def _apply(self, row: PersonRow, person: Person) -> None:
        row.couple_id, row.appellation, row.status = person.couple_id, person.appellation, person.status.value
        row.age_band_enc = self._cipher.encrypt(person.age_band.value) if person.age_band else None
        row.walking_pace_enc = self._cipher.encrypt(person.walking_pace.value) if person.walking_pace else None
        row.delete_scheduled_at, row.consented_at = person.delete_scheduled_at, person.consented_at
        row.first_started_at, row.day6_notice_sent_at = person.first_started_at, person.day6_notice_sent_at

    def add_person(self, person: Person) -> None:
        """새 사람 행을 추가함. 같은 번호가 있으면 IntegrityError."""
        with self._context.session() as session:
            row = PersonRow(person_id=person.person_id, registered_by_child_id=person.registered_by_child_id,
                            phone_enc=self._cipher.encrypt(person.phone_number),
                            phone_hash=self._cipher.search_hash(person.phone_number),
                            registered_at=person.registered_at, appellation=person.appellation,
                            status=person.status.value)
            self._apply(row, person)
            session.add(row)
            session.flush()

    def get_person(self, person_id: str, for_update: bool = False) -> Person | None:
        """사람 1건을 조회함. for_update면 행을 잠금."""
        with self._context.session() as session:
            statement = select(PersonRow).where(PersonRow.person_id == person_id)
            row = session.execute(statement.with_for_update() if for_update else statement).scalar_one_or_none()
            return self._person(row) if row else None

    def find_person_by_phone(self, phone_number: str) -> Person | None:
        """검색 해시로 전화번호 주인을 찾음."""
        with self._context.session() as session:
            row = session.execute(select(PersonRow).where(
                PersonRow.phone_hash == self._cipher.search_hash(phone_number))).scalar_one_or_none()
            return self._person(row) if row else None

    def list_persons_by_couple(self, couple_id: str) -> list[Person]:
        """부부에 속한 사람 목록을 등록 순서대로 반환함."""
        with self._context.session() as session:
            rows = session.execute(select(PersonRow).where(PersonRow.couple_id == couple_id)
                                   .order_by(PersonRow.registered_at, PersonRow.person_id)).scalars().all()
            return [self._person(r) for r in rows]

    def list_persons_by_child(self, child_id: str, unpaired_only: bool = False) -> list[Person]:
        """자녀가 대리등록한 사람 목록을 반환함(unpaired_only면 부부 미지정만)."""
        with self._context.session() as session:
            statement = select(PersonRow).where(PersonRow.registered_by_child_id == child_id)
            if unpaired_only:
                statement = statement.where(PersonRow.couple_id.is_(None))
            rows = session.execute(statement.order_by(PersonRow.registered_at, PersonRow.person_id)).scalars().all()
            return [self._person(r) for r in rows]

    def update_person(self, person: Person) -> None:
        """바뀐 사람 값을 저장함."""
        with self._context.session() as session:
            row = session.get(PersonRow, person.person_id)
            if row is not None:
                self._apply(row, person)
                session.flush()

    def delete_person(self, person_id: str) -> None:
        """사람 행을 삭제함. 기기 · 번호 · 연결 · 공개 설정은 외래 키 CASCADE로 함께 지워짐."""
        with self._context.session() as session:
            session.execute(delete(PersonRow).where(PersonRow.person_id == person_id))

    def list_notice_targets(self, notice_until: datetime) -> list[Person]:
        """첫 시작도 안내도 안 했고 삭제 예정 시각이 상한 이전인 사람을 반환함."""
        with self._context.session() as session:
            rows = session.execute(select(PersonRow).where(
                PersonRow.first_started_at.is_(None), PersonRow.day6_notice_sent_at.is_(None),
                PersonRow.delete_scheduled_at.is_not(None), PersonRow.delete_scheduled_at <= notice_until)
                .order_by(PersonRow.registered_at, PersonRow.person_id)).scalars().all()
            return [self._person(r) for r in rows]

    def list_expired_pending(self, now: datetime) -> list[Person]:
        """삭제 예정 시각이 지났고 첫 시작을 안 한 사람을 반환함."""
        with self._context.session() as session:
            rows = session.execute(select(PersonRow).where(
                PersonRow.first_started_at.is_(None), PersonRow.delete_scheduled_at.is_not(None),
                PersonRow.delete_scheduled_at <= now).order_by(PersonRow.registered_at)).scalars().all()
            return [self._person(r) for r in rows]
