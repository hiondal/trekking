"""인증 의존성: 토큰(local_jwt) 또는 게이트웨이가 풀어 준 클레임 머리글(gateway_claims)에서 클레임을 만듦."""

from fastapi import Request

from app.application.container import ServiceContainer
from app.application.models.common import AdminClaims, ChildLinkClaims, ParentClaims, unauthorized

GATEWAY_PERSON_ID = "X-Auth-Person-Id"
GATEWAY_COUPLE_ID = "X-Auth-Couple-Id"
GATEWAY_DEVICE_ID = "X-Auth-Device-Id"
GATEWAY_CHILD_ID = "X-Auth-Child-Id"
GATEWAY_ACCEPTED_PARENTS = "X-Auth-Accepted-Parent-Ids"
GATEWAY_OPERATOR_ID = "X-Auth-Operator-Id"
GATEWAY_ROLES = "X-Auth-Roles"


def services(request: Request) -> ServiceContainer:
    """앱에 주입된 서비스 묶음."""
    container: ServiceContainer = request.app.state.service
    return container


def _bearer(request: Request) -> str:
    """Authorization: Bearer 값. 없으면 401."""
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized()
    return token.strip()


def _gateway_mode(request: Request) -> bool:
    """게이트웨이 클레임 모드인지."""
    return str(request.app.state.auth_mode) == "gateway_claims"


def _csv(value: str) -> tuple[str, ...]:
    """쉼표 목록."""
    return tuple(item.strip() for item in value.split(",") if item.strip())


def parent_claims(request: Request) -> ParentClaims:
    """부모님 클레임."""
    if _gateway_mode(request):
        person, couple = request.headers.get(GATEWAY_PERSON_ID), request.headers.get(GATEWAY_COUPLE_ID)
        if not person or not couple:
            raise unauthorized()
        return ParentClaims(person, couple, request.headers.get(GATEWAY_DEVICE_ID))
    return services(request).auth.parent(_bearer(request))


def child_link_claims(request: Request) -> ChildLinkClaims:
    """자녀 링크 열쇠 클레임."""
    if _gateway_mode(request):
        child, couple = request.headers.get(GATEWAY_CHILD_ID), request.headers.get(GATEWAY_COUPLE_ID)
        if not child or not couple:
            raise unauthorized()
        return ChildLinkClaims(child, couple, _csv(request.headers.get(GATEWAY_ACCEPTED_PARENTS, "")))
    return services(request).auth.child_link(_bearer(request))


def admin_claims(request: Request) -> AdminClaims:
    """운영자 클레임(역할 확인은 업무 서비스가 함)."""
    if _gateway_mode(request):
        operator = request.headers.get(GATEWAY_OPERATOR_ID)
        if not operator:
            raise unauthorized()
        return AdminClaims(operator, _csv(request.headers.get(GATEWAY_ROLES, "")))
    return services(request).auth.admin(_bearer(request))
