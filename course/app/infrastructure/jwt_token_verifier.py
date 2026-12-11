"""토큰 검증 어댑터(AUTH_MODE=local_jwt): 사람 토큰 · 서비스 토큰 ES256 서명 · 기한 · 대상 검증."""

from __future__ import annotations

from typing import Any

import jwt

from app.application.models.common import CourseError
from app.application.models.records import ServiceClaims
from app.application.ports import TokenVerifierPort

SERVICE_AUDIENCE = "course"  # 서비스 토큰 aud(이 서비스 이름, 회원 yaml 규약)
UNAUTHORIZED_MESSAGE = "다시 로그인해 주세요"
FORBIDDEN_MESSAGE = "이 기능을 쓸 권한이 없어요"


def _pem(value: str) -> str:
    """환경변수에 한 줄로 넣은 PEM의 \\n 표기를 실제 줄바꿈으로 바꿈."""
    return value.replace("\\n", "\n")


class JwtTokenVerifier(TokenVerifierPort):
    """TokenVerifierPort를 PyJWT로 구현함. 공개 키는 설정에서 받음."""

    def __init__(
        self, human_public_key: str, service_public_key: str, algorithm: str, service_algorithm: str | None = None
    ):
        """algorithm은 사람 토큰, service_algorithm은 서비스 토큰 서명 방식(비우면 algorithm과 같음)."""
        self._human_key, self._service_key, self._algorithm = (
            _pem(human_public_key),
            _pem(service_public_key),
            algorithm,
        )
        self._service_algorithm = service_algorithm or algorithm

    def verify_human(self, token: str) -> dict[str, Any]:
        """사람(부모님 · 운영자) 토큰을 검증하고 클레임을 돌려줌. 예외: 검증 실패면 CourseError(UNAUTHORIZED, 401)."""
        try:
            return jwt.decode(token, self._human_key, algorithms=[self._algorithm], options={"require": ["exp", "sub"]})
        except (jwt.PyJWTError, ValueError) as exc:  # 키 미설정(ValueError 포함)도 거부로 처리
            raise CourseError("UNAUTHORIZED", UNAUTHORIZED_MESSAGE, 401) from exc

    def verify_service(self, token: str) -> ServiceClaims:
        """서비스 토큰(aud = 코스)을 검증함.

        예외: 서비스 토큰이 아니고 사람 토큰으로는 유효하면 CourseError(FORBIDDEN, 403), 그 밖은 UNAUTHORIZED 401.
        """
        try:
            claims = jwt.decode(
                token,
                self._service_key,
                algorithms=[self._service_algorithm],
                audience=SERVICE_AUDIENCE,
                options={"require": ["exp", "sub", "aud"]},
            )
        except (jwt.PyJWTError, ValueError) as exc:
            try:
                self.verify_human(token)
            except CourseError:
                raise CourseError("UNAUTHORIZED", UNAUTHORIZED_MESSAGE, 401) from exc
            raise CourseError("FORBIDDEN", FORBIDDEN_MESSAGE, 403) from exc
        return ServiceClaims(subject=str(claims["sub"]))
