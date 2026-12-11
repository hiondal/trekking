"""인증 의존성.

AUTH_MODE에 따라 토큰을 직접 검증(local_jwt)하거나 게이트웨이가 넘긴 클레임 헤더를 읽음(gateway_claims).
"""

from __future__ import annotations

from fastapi import Request

from app.application.models.common import CourseError
from app.application.models.records import OperatorClaims, ParentClaims, ServiceClaims
from app.presentation.deps import get_services

# 회원 서비스가 발급하는 사람 토큰 종류(typ). 자녀 열쇠(child_link) · 연결 단계(setup) 등은 거부함
PARENT_TOKEN_TYPE = "parent"
OPERATOR_TOKEN_TYPE = "operator"
OPERATOR_ROLE = "COURSE_MANAGER"  # 운영자 역할 '코스 관리'(개발 계획 Q-6)
DEPARTURE_CALLER = "outing-service"  # S-2 출발 확인은 나들이 서비스만 부름(API 계약, 호출자 이름 규약 {서비스}-service)
UNAUTHORIZED_MESSAGE = "다시 로그인해 주세요"
FORBIDDEN_MESSAGE = "이 기능을 쓸 권한이 없어요"
BEARER_PREFIX = "bearer "
HEADER_PERSON, HEADER_COUPLE, HEADER_DEVICE, HEADER_ROLE = (
    "x-claim-person-id",
    "x-claim-couple-id",
    "x-claim-device-id",
    "x-claim-role",
)  # 게이트웨이 클레임 헤더(HLA 8.1.1)


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith(BEARER_PREFIX) or not header[len(BEARER_PREFIX) :].strip():
        raise CourseError("UNAUTHORIZED", UNAUTHORIZED_MESSAGE, 401)
    return header[len(BEARER_PREFIX) :].strip()


def _unauthorized() -> CourseError:
    return CourseError("UNAUTHORIZED", UNAUTHORIZED_MESSAGE, 401)


def parent_claims(request: Request) -> ParentClaims:
    """부모님 클레임을 돌려줌. 예외: 토큰 · 헤더가 없거나 부모님 토큰(typ=parent)이 아니거나
    부부 번호가 없으면 CourseError(UNAUTHORIZED, 401)."""
    if request.app.state.config.auth_mode == "gateway_claims":
        person, couple = request.headers.get(HEADER_PERSON), request.headers.get(HEADER_COUPLE)
        if not person or not couple:
            raise _unauthorized()
        return ParentClaims(person, couple, request.headers.get(HEADER_DEVICE))
    claims = get_services(request).tokens.verify_human(_bearer(request))
    if claims.get("typ") != PARENT_TOKEN_TYPE or not claims.get("couple_id"):
        raise _unauthorized()
    return ParentClaims(str(claims["sub"]), str(claims["couple_id"]), claims.get("device_id"))


def operator_claims(request: Request) -> OperatorClaims:
    """운영자 클레임을 돌려줌.

    예외: 인증 없음 401, '코스 관리' 역할이 없으면 CourseError(FORBIDDEN, 403).
    """
    if request.app.state.config.auth_mode == "gateway_claims":
        person = request.headers.get(HEADER_PERSON)
        if not person:
            raise _unauthorized()
        roles = {r.strip() for r in request.headers.get(HEADER_ROLE, "").split(",") if r.strip()}
        operator = OperatorClaims(person, frozenset(roles))
    else:
        claims = get_services(request).tokens.verify_human(_bearer(request))
        # 자녀 열쇠 등은 401, 부모님 토큰은 역할이 없어 아래에서 403
        if claims.get("typ") not in (OPERATOR_TOKEN_TYPE, PARENT_TOKEN_TYPE):
            raise _unauthorized()
        operator = OperatorClaims(str(claims["sub"]), frozenset(claims.get("roles", [])))
    if OPERATOR_ROLE not in operator.roles:
        raise CourseError("FORBIDDEN", FORBIDDEN_MESSAGE, 403)
    return operator


def departure_caller(request: Request) -> ServiceClaims:
    """S-2 호출 서비스를 확인함.

    예외: 서비스 토큰이 아니면 401(사람 토큰은 403), 나들이가 아닌 서비스면 CourseError(FORBIDDEN, 403).
    """
    claims = get_services(request).tokens.verify_service(_bearer(request))
    if claims.subject != DEPARTURE_CALLER:
        raise CourseError("FORBIDDEN", FORBIDDEN_MESSAGE, 403)
    return claims
