"""동의 경로(/consents): 동의 화면 · 동의 제출(연결 단계 토큰 전용)."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.models.api import (
    ConsentDocumentResponse,
    ConsentFormResponse,
    ConsentSubmitRequest,
    ConsentSubmitResponse,
)
from app.application.models.auth import TokenClaims
from app.application.models.common import ErrorResponse
from app.domain.enums import TokenKind
from app.presentation.claims import ApiContext

_ERRORS: dict[int | str, dict[str, Any]] = {400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}


def build_consent_router(api: ApiContext) -> APIRouter:
    """연결 단계 토큰(setupAuth)으로만 부를 수 있는 동의 경로를 만듦(자녀 대신 동의 0건)."""
    router = APIRouter(prefix="/consents", tags=["Consent"])
    setup = Depends(api.guard(TokenKind.SETUP))

    @router.get("/form", response_model=ConsentFormResponse, response_model_exclude_none=True, responses=_ERRORS,
                operation_id="getConsentForm")
    def get_consent_form(claims: Annotated[TokenClaims, setup]) -> ConsentFormResponse:
        """동의 화면 정보."""
        return api.services().consent.form(claims)

    @router.post("", response_model=ConsentSubmitResponse, response_model_exclude_none=True, responses=_ERRORS,
                 operation_id="submitConsent")
    def submit_consent(body: ConsentSubmitRequest, claims: Annotated[TokenClaims, setup]) -> ConsentSubmitResponse:
        """동의 · 본인 정보 확인 제출."""
        return api.services().consent.submit(claims, body)

    return router


def build_consent_document_router(api: ApiContext) -> APIRouter:
    """로그인한 부모님(parentAuth)이 가입 뒤 받는 동의(위치 동의 등)의 현재 문서를 보는 경로."""
    router = APIRouter(prefix="/consent-documents", tags=["Consent"])
    parent = Depends(api.guard(TokenKind.PARENT))

    @router.get("/{consent_type}", response_model=ConsentDocumentResponse, response_model_exclude_none=True,
                responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
                operation_id="getCurrentConsentDocument")
    def get_current_consent_document(consent_type: str, _claims: Annotated[TokenClaims, parent]
                                     ) -> ConsentDocumentResponse:
        """현재 동의 문서(판 · 제목 · 요약)."""
        return api.services().consent.current_document(consent_type)

    return router
