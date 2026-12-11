"""이용권 기능 관심 기록 서비스(UFR-CRSE-070). 결제 화면 · 결제 정보 입력 0건."""

from __future__ import annotations

from app.application.models.api import PassInterestResponse
from app.application.models.common import CourseError
from app.application.models.records import ParentClaims
from app.application.ports import ClockPort, ConfigPort, InterestRepositoryPort, UnitOfWorkPort
from app.application.services.common import Messages
from app.application.services.policy import load_policy


class PassInterestService:
    """[관심 있어요]를 (부부, 기능) 한 번만 기록함."""

    def __init__(self, interests: InterestRepositoryPort, uow: UnitOfWorkPort, clock: ClockPort, config: ConfigPort):
        self._interests, self._uow, self._clock, self._config = interests, uow, clock, config

    def record(self, claims: ParentClaims, feature_code: str) -> PassInterestResponse:
        """관심을 기록함. 이미 있어도 같은 응답(멱등).

        예외: 설정 pass_features 허용 목록에 없는 기능이면 CourseError(INVALID_REQUEST, 400).
        """
        policy = load_policy(self._config)
        allowed = {f["feature_code"] for f in policy.value("pass_features")}
        if feature_code not in allowed:
            raise CourseError(
                "INVALID_REQUEST", Messages.UNKNOWN_FEATURE, 400, [{"field": "feature_code", "reason": "NOT_ALLOWED"}]
            )
        with self._uow.transaction():
            self._interests.add_if_absent(claims.couple_id, feature_code, self._clock.now())
        return PassInterestResponse(feature_code=feature_code, message=str(policy.value("pass_interest_message")))
