"""비밀 값 해시 어댑터: 핀 · 일회용 번호는 소금 포함 느린 해시(scrypt), 긴 난수 값은 빠른 HMAC."""
import base64
import hashlib
import hmac
import os

from app.application.ports import SecretHasherPort

_SALT_BYTES = 16


class ScryptSecretHasher(SecretHasherPort):
    """SecretHasherPort를 표준 라이브러리 scrypt와 HMAC-SHA256으로 구현함."""

    def __init__(self, hmac_key: bytes, cost_exponent: int):
        self._hmac_key = hmac_key
        self._n = 2 ** cost_exponent  # CPU · 메모리 비용(N). 비용은 설정에서 받음

    def _scrypt(self, secret: str, salt: bytes, n: int) -> bytes:
        return hashlib.scrypt(secret.encode("utf-8"), salt=salt, n=n, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)

    def hash_secret(self, secret: str) -> str:
        """'scrypt$지수$소금$해시' 형식으로 반환함. 비용 지수를 함께 적어 두어 설정을 바꿔도 옛 해시를 검증함."""
        salt = os.urandom(_SALT_BYTES)
        digest = self._scrypt(secret, salt, self._n)
        exponent = self._n.bit_length() - 1
        return f"scrypt${exponent}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"

    def verify_secret(self, secret: str, hashed: str) -> bool:
        """원문과 저장 해시가 같으면 True. 형식이 깨진 해시는 False."""
        try:
            scheme, exponent, salt_b64, digest_b64 = hashed.split("$")
            if scheme != "scrypt":
                return False
            expected = base64.b64decode(digest_b64)
            actual = self._scrypt(secret, base64.b64decode(salt_b64), 2 ** int(exponent))
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(actual, expected)

    def digest(self, value: str) -> str:
        """긴 난수 값(열쇠 · 토큰)의 HMAC-SHA256 hex를 반환함."""
        return hmac.new(self._hmac_key, value.encode("utf-8"), hashlib.sha256).hexdigest()
