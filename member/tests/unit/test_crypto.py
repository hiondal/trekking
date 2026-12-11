"""칸 암호화 · 느린 해시 어댑터 시험."""
import base64
import os

import pytest

from app.infrastructure.field_cipher import FieldCipher
from app.infrastructure.secret_hasher import ScryptSecretHasher

KEY = base64.b64encode(os.urandom(32)).decode()


def test_cipher_round_trip_and_randomized():
    """같은 평문도 암호문이 매번 달라지고 복호화하면 원문이 돌아옴."""
    cipher = FieldCipher(KEY, 1, b"search")
    a, b = cipher.encrypt_text("01011112222"), cipher.encrypt_text("01011112222")
    assert a != b
    assert cipher.decrypt_text(a) == "01011112222"


def test_search_hash_is_stable_and_keyed():
    """검색 해시는 같은 입력에 같고 키가 다르면 다름."""
    assert FieldCipher(KEY, 1, b"k1").search_hash("x") == FieldCipher(KEY, 1, b"k1").search_hash("x")
    assert FieldCipher(KEY, 1, b"k1").search_hash("x") != FieldCipher(KEY, 1, b"k2").search_hash("x")


def test_old_key_version_still_decrypts():
    """키를 돌려도 이전 판 키로 만든 암호문을 읽을 수 있음."""
    old_key = base64.b64encode(os.urandom(32)).decode()
    blob = FieldCipher(old_key, 1, b"s").encrypt_text("값")
    rotated = FieldCipher(KEY, 2, b"s", previous_keys={1: old_key})
    assert rotated.decrypt_text(blob) == "값"


def test_short_key_rejected():
    """32바이트가 아닌 키는 거부함."""
    with pytest.raises(ValueError):
        FieldCipher(base64.b64encode(b"short").decode(), 1, b"s")


def test_hasher_verifies_only_matching_secret():
    """핀 해시는 맞는 값만 통과시키고 솔트 때문에 같은 값도 해시가 다름."""
    hasher = ScryptSecretHasher(b"hmac", 10)
    h1, h2 = hasher.hash_secret("123456"), hasher.hash_secret("123456")
    assert h1 != h2
    assert hasher.verify_secret("123456", h1)
    assert not hasher.verify_secret("123457", h1)
