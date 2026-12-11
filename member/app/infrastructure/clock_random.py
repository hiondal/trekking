"""시계 · 난수 어댑터(ClockPort · RandomPort 구현)."""
import secrets
import uuid
from datetime import UTC, datetime

from app.application.ports import ClockPort, RandomPort


class SystemClock(ClockPort):
    """운영체제 UTC 시각을 반환하는 시계."""

    def now(self) -> datetime:
        """현재 UTC 시각(tz 포함)을 반환함."""
        return datetime.now(UTC)


class SecureRandom(RandomPort):
    """secrets 모듈 기반 난수 공급기. 번호 · 열쇠는 예측 불가능해야 하므로 random 모듈을 쓰지 않음."""

    def numeric_code(self, length: int) -> str:
        """숫자로만 된 일회용 번호를 만듦(앞자리 0 허용)."""
        return "".join(secrets.choice("0123456789") for _ in range(length))

    def token_hex(self, nbytes: int) -> str:
        """16진 난수 문자열을 만듦."""
        return secrets.token_hex(nbytes)

    def new_id(self) -> str:
        """새 UUID(v4) 문자열을 만듦."""
        return str(uuid.uuid4())

    def choice(self, items: list[str]) -> str:
        """후보 중 하나를 고름. 빈 목록이면 IndexError."""
        if not items:
            raise IndexError("후보가 비어 있음")
        return secrets.choice(items)
