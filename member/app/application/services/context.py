"""서비스 공용 문맥: 포트 묶음과 정책 · 감사 · 아웃박스 적재 도우미."""
from dataclasses import dataclass

from app.application.models.policy import MemberPolicy, MessageTexts
from app.application.ports import (
    AuditLogRepositoryPort,
    ChildRepositoryPort,
    ClockPort,
    ConfigPort,
    ConsentRepositoryPort,
    CoupleRepositoryPort,
    DeviceRepositoryPort,
    OutboxPort,
    ProcessedEventPort,
    RandomPort,
    RevocationListPort,
    RightsRequestRepositoryPort,
    SecretHasherPort,
    SmsLogRepositoryPort,
    TokenIssuerPort,
    UnitOfWorkPort,
    VerificationRepositoryPort,
)
from app.domain.entities import AuditEntry


@dataclass
class MemberContext:
    """서비스들이 함께 쓰는 포트 묶음(bootstrap이 구현체를 넣음)."""

    clock: ClockPort
    random: RandomPort
    uow: UnitOfWorkPort
    config: ConfigPort
    hasher: SecretHasherPort
    couples: CoupleRepositoryPort
    children: ChildRepositoryPort
    codes: VerificationRepositoryPort
    devices: DeviceRepositoryPort
    revocations: RevocationListPort
    tokens: TokenIssuerPort
    consents: ConsentRepositoryPort
    audits: AuditLogRepositoryPort
    rights: RightsRequestRepositoryPort
    sms_logs: SmsLogRepositoryPort
    outbox: OutboxPort
    processed: ProcessedEventPort

    def policy(self) -> MemberPolicy:
        """설정 표에서 현재 정책을 읽음."""
        return MemberPolicy.from_snapshot(self.config.get_snapshot())

    def texts(self) -> MessageTexts:
        """설정 표에서 현재 문구 틀을 읽음."""
        return MessageTexts(self.config.get_snapshot())

    def audit(self, actor_id: str, actor_role: str, action: str, target_id: str, reason: str | None = None) -> None:
        """감사 기록 한 줄을 남김(전화번호 원문 금지)."""
        self.audits.add(AuditEntry(actor_id=actor_id, actor_role=actor_role, action=action, target_id=target_id,
                                   occurred_at=self.clock.now(), reason=reason))
