"""전화번호 규칙: 형식 확인과 가린 번호 만들기."""
import re

_MOBILE = re.compile(r"^010[0-9]{8}$")


def is_mobile_number(phone_number: str) -> bool:
    """010으로 시작하는 11자리 휴대폰 번호인지 확인함."""
    return bool(_MOBILE.match(phone_number))


def mask_phone(phone_number: str) -> str:
    """가운데 4자리를 가린 번호를 반환함(예: 010-****-1234). 원문은 응답에 싣지 않음."""
    return f"{phone_number[:3]}-****-{phone_number[-4:]}"
