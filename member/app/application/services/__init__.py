"""회원 서비스 비즈니스 흐름 패키지."""
from dataclasses import dataclass


@dataclass(frozen=True)
class MemberServices:
    """회원 서비스 유스케이스 묶음. 서비스 클래스는 구현 단계에서 필드로 추가함."""
