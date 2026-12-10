"""구현체 생성·주입을 담당하는 유일한 조립 지점."""
from app.infrastructure.settings import load_settings


def create_service():
    """설정 로딩 → 구현체 생성 → 서비스 조립 순서로 애플리케이션 서비스를 반환함.

    방법: 골격 단계에서는 설정 로딩만 수행함. 어댑터 생성과 서비스 조립은 개발 단계 조립 단계에서 채움.
    예외: 조립 전에 업무 엔드포인트가 호출되면 NotImplementedError를 발생시킴.
    """
    load_settings()
    raise NotImplementedError("서비스 조립은 개발 단계 조립 단계에서 구현함")
