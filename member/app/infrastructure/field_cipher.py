"""칸 암호(AES-256-GCM)와 검색용 해시(HMAC-SHA256). 전화번호 · 체력 · 이름 같은 개인 정보 칸 전용."""
import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_NONCE_BYTES = 12


class FieldCipher:
    """키 판 번호(1바이트) + 무작위 값(nonce) + 암호문 순서로 이어 붙인 바이트열을 만듦.

    키를 바꿀 때는 새 판 번호의 키를 `previous_keys`에 옛 키와 함께 넣어 옛 데이터를 읽을 수 있게 함.
    """

    def __init__(self, key_b64: str, key_version: int, search_key: bytes,
                 previous_keys: dict[int, str] | None = None):
        keys = {key_version: base64.b64decode(key_b64)}
        for version, value in (previous_keys or {}).items():
            keys[version] = base64.b64decode(value)
        if any(len(k) != 32 for k in keys.values()):
            raise ValueError("칸 암호 키는 32바이트(base64)여야 함")
        self._keys = {v: AESGCM(k) for v, k in keys.items()}
        self._version = key_version
        self._search_key = search_key

    def encrypt(self, plain: str) -> bytes:
        """평문 문자열을 암호화함. 같은 평문도 호출마다 결과가 달라짐."""
        nonce = os.urandom(_NONCE_BYTES)
        sealed = self._keys[self._version].encrypt(nonce, plain.encode("utf-8"), None)
        return bytes([self._version]) + nonce + sealed

    def decrypt(self, blob: bytes) -> str:
        """encrypt가 만든 바이트열을 평문으로 되돌림. 키 판 번호나 값이 틀리면 예외."""
        version, nonce, sealed = blob[0], blob[1:1 + _NONCE_BYTES], blob[1 + _NONCE_BYTES:]
        return self._keys[version].decrypt(nonce, sealed, None).decode("utf-8")

    def search_hash(self, plain: str) -> str:
        """같은 평문이 항상 같은 값이 되는 검색용 해시(HMAC-SHA256 hex 64자)."""
        return hmac.new(self._search_key, plain.encode("utf-8"), hashlib.sha256).hexdigest()

    def encrypt_text(self, plain: str) -> str:
        """JSON 칸에 넣을 수 있도록 암호문을 문자열(base64)로 반환함."""
        return base64.b64encode(self.encrypt(plain)).decode("ascii")

    def decrypt_text(self, text: str) -> str:
        """encrypt_text가 만든 문자열을 평문으로 되돌림."""
        return self.decrypt(base64.b64decode(text))
