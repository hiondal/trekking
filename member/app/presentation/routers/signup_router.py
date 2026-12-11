"""대리등록 경로(/signup/*): 번호 등록 · 확인번호 · 닉네임 추천 · 부부 정보 준비 · 시작 문자."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import (
    CoupleProfileRequest,
    CoupleProfileResponse,
    NicknameSuggestionResponse,
    ParentRegistrationRequest,
    ParentRegistrationResponse,
    ResendAcceptedResponse,
    StartMessageResendRequest,
    StartMessageStatusResponse,
    VerificationConfirmRequest,
    VerificationConfirmResponse,
    VerificationResendRequest,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 429: {"model": ErrorResponse}}


def build_signup_router(api: ApiContext) -> APIRouter:
    """자녀 링크 열쇠로 부르는 대리등록 경로를 만듦. 요청 변환 · 서비스 호출만 함."""
    router = APIRouter(prefix="/signup", tags=["Signup"])
    child = Depends(api.guard(TokenKind.CHILD_LINK))
    Child = Annotated[TokenClaims, child]

    @router.post("/registrations", status_code=201, response_model=ParentRegistrationResponse,
                 response_model_exclude_none=True, responses={400: _ERRORS[400], 429: _ERRORS[429]},
                 operation_id="registerParentNumbers")
    def register_parent_numbers(body: ParentRegistrationRequest) -> ParentRegistrationResponse:
        """두 분 번호 등록(공개 경로)."""
        return api.services().signup.register(body)

    @router.post("/verifications/resend", status_code=202, response_model=ResendAcceptedResponse,
                 responses=_ERRORS, operation_id="resendVerificationCode")
    def resend_verification_code(body: VerificationResendRequest, claims: Child) -> ResendAcceptedResponse:
        """확인번호 다시 보내기."""
        return api.services().signup.resend_verification(claims, body.phone_number)

    @router.post("/verifications/confirm", response_model=VerificationConfirmResponse,
                 responses={**_ERRORS, 423: {"model": ErrorResponse}}, operation_id="confirmVerificationCode")
    def confirm_verification_code(body: VerificationConfirmRequest, claims: Child) -> VerificationConfirmResponse:
        """확인번호 넣기."""
        return api.services().signup.confirm_verification(claims, body.phone_number, body.verification_code)

    @router.get("/nickname-suggestion", response_model=NicknameSuggestionResponse, responses=_ERRORS,
                operation_id="suggestCoupleNickname")
    def suggest_couple_nickname(claims: Child) -> NicknameSuggestionResponse:
        """부부 닉네임 추천."""
        return api.services().signup.suggest_nickname(claims)

    @router.post("/couple-profile", status_code=201, response_model=CoupleProfileResponse,
                 responses={**_ERRORS, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
                 operation_id="prepareCoupleProfile")
    def prepare_couple_profile(body: CoupleProfileRequest, claims: Child) -> CoupleProfileResponse:
        """두 분 정보 준비."""
        return api.services().signup.prepare_profile(claims, body)

    @router.get("/start-messages", response_model=StartMessageStatusResponse, response_model_exclude_none=True,
                responses=_ERRORS, operation_id="getStartMessageStatus")
    def get_start_message_status(claims: Child) -> StartMessageStatusResponse:
        """시작 문자 발송 상태."""
        return api.services().signup.start_message_status(claims)

    @router.post("/start-messages/resend", status_code=202, response_model=ResendAcceptedResponse,
                 responses=_ERRORS, operation_id="resendStartMessage")
    def resend_start_message(body: StartMessageResendRequest, claims: Child) -> ResendAcceptedResponse:
        """시작 문자 다시 보내기."""
        return api.services().signup.resend_start_message(claims, body.phone_number)

    return router
