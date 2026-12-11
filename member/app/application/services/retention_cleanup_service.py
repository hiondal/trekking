"""보관 기간 정리 서비스: 기간이 지난 확인번호 · 문자 기록 · 아웃박스 · 처리한 사건을 지움."""
from app.application.ports import RetentionPort
from app.application.services.context import MemberContext


class RetentionCleanupService:
    """설정 표의 보관 일수를 기준으로 표별 오래된 행을 지움."""

    def __init__(self, ctx: MemberContext, retention: RetentionPort):
        self.ctx = ctx
        self.retention = retention

    def run_once(self) -> dict[str, int]:
        """정리를 한 번 실행하고 표별 지운 수를 반환함."""
        with self.ctx.uow.transaction():
            return self.retention.purge_expired(self.ctx.clock.now(), self.ctx.policy().retention)
