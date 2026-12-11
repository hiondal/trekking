"""부부 이름 규칙: 한글 · 영어 · 숫자 1 ~ 10자, 단어 사이 띄어쓰기 한 칸까지(명세 couple_nickname pattern)."""
import pytest
from pydantic import ValidationError

from app.application.models.api import ProfileCorrection
from app.domain.profile_rules import is_valid_nickname

ALLOWED = ["솔바람 부부", "북한산부부", "산들 A", "가", "a b c", "1234567890", "한글 영어 12"]
REJECTED = [" 앞공백", "뒤공백 ", "두  칸", "특수!", "12345678901", "열한글자이름입니다아아", "산🙂", "", " ", "탭\t키", "줄\n바꿈", "끝줄\n"]


def _correction_cls():
    return ProfileCorrection


@pytest.mark.parametrize("name", ALLOWED)
def test_domain_allows(name):
    assert is_valid_nickname(name) is True


@pytest.mark.parametrize("name", REJECTED)
def test_domain_rejects(name):
    assert is_valid_nickname(name) is False


@pytest.mark.parametrize("name", ALLOWED)
def test_request_model_allows(name):
    assert ProfileCorrection(couple_nickname=name).couple_nickname == name


@pytest.mark.parametrize("name", REJECTED)
def test_request_model_rejects(name):
    with pytest.raises(ValidationError):
        ProfileCorrection(couple_nickname=name)
