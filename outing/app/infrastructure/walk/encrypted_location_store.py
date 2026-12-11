"""위치 저장 칸(outing_location 전용 계정 · AES-256-GCM 좌표 암호 · 월 파티션)."""

import base64
import os
import struct
from datetime import date

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import Engine, text

from app.application.ports import LocationCipherPort, LocationStorePort
from app.domain.walk.entities import StoredLocationPoint
from app.infrastructure.mariadb_unit_of_work import from_db_required, to_db

NONCE_BYTES = 12
COORD_FORMAT = ">dd"


class AesGcmLocationCipher(LocationCipherPort):
    """로컬 대칭 키 구현(운영은 같은 모양의 KMS 데이터 키). 암호문 = 키 판 길이 · 키 판 · 논스 · 암호."""

    def __init__(self, key_id: str, key_b64: str) -> None:
        key = base64.b64decode(key_b64)
        if len(key) != 32:
            raise ValueError("LOCATION_ENCRYPTION_KEY must be base64 of 32 bytes")
        self._key_id = key_id.encode()
        if len(self._key_id) > 16:
            raise ValueError("LOCATION_ENCRYPTION_KEY_ID must be 16 bytes or less")
        self._aead = AESGCM(key)
        self._keys = {self._key_id: self._aead}

    def encrypt(self, lat: float, lng: float) -> bytes:
        """좌표 암호화(키 판 머리 포함, 96바이트 이하)."""
        nonce = os.urandom(NONCE_BYTES)
        sealed = self._aead.encrypt(nonce, struct.pack(COORD_FORMAT, lat, lng), self._key_id)
        return bytes([len(self._key_id)]) + self._key_id + nonce + sealed

    def decrypt(self, cipher: bytes) -> tuple[float, float]:
        """좌표 복호화."""
        size = cipher[0]
        key_id = cipher[1 : 1 + size]
        nonce = cipher[1 + size : 1 + size + NONCE_BYTES]
        sealed = cipher[1 + size + NONCE_BYTES :]
        aead = self._keys.get(key_id)
        if aead is None:
            raise ValueError("unknown location key id")
        lat, lng = struct.unpack(COORD_FORMAT, aead.decrypt(nonce, sealed, key_id))
        return float(lat), float(lng)


class EncryptedLocationStore(LocationStorePort):
    """location_point 표(위치 전용 엔진, 앱 계정과 분리)."""

    def __init__(self, engine: Engine, cipher: LocationCipherPort) -> None:
        self._engine = engine
        self._cipher = cipher

    def save_points(self, points: list[StoredLocationPoint], expires_on: date) -> int:
        """멱등 저장."""
        params = [
            {
                "p": pt.person_id,
                "s": pt.seq,
                "r": to_db(pt.recorded_at),
                "o": pt.outing_id,
                "c": self._cipher.encrypt(pt.lat, pt.lng),
                "a": round(pt.accuracy_meters, 1),
                "act": pt.active,
                "x": pt.excluded_from_judgement,
                "e": expires_on,
            }
            for pt in points
        ]
        inserted = 0
        with self._engine.begin() as conn:
            for item in params:
                result = conn.execute(
                    text(
                        "INSERT INTO location_point (person_id, seq, recorded_at, outing_id, coord_cipher, "
                        "accuracy_meters, active, excluded_from_judgement, expires_on) VALUES "
                        "(:p, :s, :r, :o, :c, :a, :act, :x, :e) ON DUPLICATE KEY UPDATE person_id = person_id"
                    ),
                    item,
                )
                inserted += 1 if result.rowcount == 1 else 0
        return inserted

    def _point(self, row: tuple) -> StoredLocationPoint:  # type: ignore[type-arg]
        """행 → 점."""
        lat, lng = self._cipher.decrypt(bytes(row[4]))
        return StoredLocationPoint(
            row[0], row[3], int(row[1]), from_db_required(row[2]), lat, lng, float(row[5]), bool(row[6]), bool(row[7])
        )

    def latest_point(self, outing_id: str, person_id: str) -> StoredLocationPoint | None:
        """판정 제외 아닌 마지막 점."""
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT person_id, seq, recorded_at, outing_id, coord_cipher, accuracy_meters, active, "
                    "excluded_from_judgement FROM location_point WHERE outing_id = :o AND person_id = :p "
                    "AND excluded_from_judgement = FALSE ORDER BY recorded_at DESC LIMIT 1"
                ),
                {"o": outing_id, "p": person_id},
            ).first()
        return self._point(tuple(row)) if row else None

    def route(self, outing_id: str, person_id: str) -> list[StoredLocationPoint]:
        """그 사람 경로."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT person_id, seq, recorded_at, outing_id, coord_cipher, accuracy_meters, active, "
                    "excluded_from_judgement FROM location_point WHERE outing_id = :o AND person_id = :p ORDER BY seq"
                ),
                {"o": outing_id, "p": person_id},
            ).fetchall()
        return [self._point(tuple(r)) for r in rows]

    def extend_expiry(self, outing_id: str, person_id: str, expires_on: date) -> int:
        """만료일 늦추기만."""
        with self._engine.begin() as conn:
            return conn.execute(
                text(
                    "UPDATE location_point SET expires_on = GREATEST(expires_on, :e) WHERE outing_id = :o "
                    "AND person_id = :p AND expires_on < :e"
                ),
                {"e": expires_on, "o": outing_id, "p": person_id},
            ).rowcount

    def set_expiry(self, outing_id: str, person_id: str, expires_on: date) -> int:
        """만료일 그대로 바꿈."""
        with self._engine.begin() as conn:
            return conn.execute(
                text("UPDATE location_point SET expires_on = :e WHERE outing_id = :o AND person_id = :p"),
                {"e": expires_on, "o": outing_id, "p": person_id},
            ).rowcount

    def delete_by_person(self, person_id: str, batch_size: int) -> int:
        """그 사람 점 묶음 반복 삭제."""
        total = 0
        while True:
            with self._engine.begin() as conn:
                deleted = conn.execute(
                    text("DELETE FROM location_point WHERE person_id = :p LIMIT :n"), {"p": person_id, "n": batch_size}
                ).rowcount
            total += deleted
            if deleted < batch_size:
                return total

    def expired_groups(self, before: date, limit: int) -> list[tuple[str, str, int]]:
        """만료 묶음."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT person_id, outing_id, COUNT(*) FROM location_point WHERE expires_on < :b "
                    "GROUP BY person_id, outing_id LIMIT :n"
                ),
                {"b": before, "n": limit},
            ).fetchall()
        return [(r[0], r[1], int(r[2])) for r in rows]

    def delete_expired(self, person_id: str, outing_id: str, before: date, batch_size: int) -> int:
        """그 묶음 만료 점 삭제."""
        total = 0
        while True:
            with self._engine.begin() as conn:
                deleted = conn.execute(
                    text(
                        "DELETE FROM location_point WHERE person_id = :p AND outing_id = :o AND expires_on < :b LIMIT "
                        ":n"
                    ),
                    {"p": person_id, "o": outing_id, "b": before, "n": batch_size},
                ).rowcount
            total += deleted
            if deleted < batch_size:
                return total

    def ensure_partitions(self, months_ahead: int, today: date) -> list[str]:
        """p_future를 쪼개 앞 달 파티션을 만듦(이미 있으면 건너뜀)."""
        with self._engine.connect() as conn:
            descriptions = [
                r[0]
                for r in conn.execute(
                    text(
                        "SELECT PARTITION_DESCRIPTION FROM information_schema.PARTITIONS "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'location_point'"
                    )
                ).fetchall()
            ]
            highest = max((int(d) for d in descriptions if d and str(d).isdigit()), default=0)
            created: list[str] = []
            year, month = today.year, today.month
            for _ in range(months_ahead + 1):
                next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
                boundary = date(next_year, next_month, 1)
                boundary_days = int(conn.execute(text("SELECT TO_DAYS(:b)"), {"b": boundary}).scalar_one())
                if boundary_days > highest:
                    name = f"p{year:04d}{month:02d}"
                    conn.execute(
                        text(
                            "ALTER TABLE location_point REORGANIZE PARTITION p_future INTO ("
                            f"PARTITION {name} VALUES LESS THAN ({boundary_days}), "
                            "PARTITION p_future VALUES LESS THAN MAXVALUE)"
                        )
                    )
                    created.append(name)
                    highest = boundary_days
                year, month = next_year, next_month
        return created

    def ping(self) -> bool:
        """위치 전용 계정 연결 확인."""
        try:
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:  # noqa: BLE001 - 준비 확인은 원인과 무관하게 DOWN
            return False
