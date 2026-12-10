"""부부 서비스: 추천 지역 변경(UFR-MEMB-120)."""
from app.application.models.api import RegionUpdateResponse
from app.application.models.auth import TokenClaims
from app.application.models.common import unauthorized
from app.application.services.context import MemberContext
from app.application.services.couple_query_service import CoupleQueryService


class CoupleService:
    """부부 공용 정보(추천 지역) 변경."""

    def __init__(self, ctx: MemberContext, couple_query: CoupleQueryService):
        self.ctx = ctx
        self.couple_query = couple_query

    def update_region(self, claims: TokenClaims, region_code: str) -> RegionUpdateResponse:
        """추천 지역을 바꾸고 프로필 판 번호를 올림. 동의한 분이 있으면 E-1을 적재함."""
        with self.ctx.uow.transaction():
            couple = self.ctx.couples.get_couple(claims.couple_id or "", for_update=True)
            if couple is None:
                raise unauthorized("UNAUTHORIZED", "다시 로그인해 주세요")
            couple.region_code = region_code
            couple.profile_version += 1
            self.ctx.couples.update_couple(couple)
            self.couple_query.enqueue_profile_changed(couple)
            self.ctx.audit(claims.subject, "PARENT", "REGION_CHANGED", couple.couple_id)
            return RegionUpdateResponse(region_code=region_code, profile_version=couple.profile_version)
