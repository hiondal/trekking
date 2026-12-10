"""설정 표 값(정책 숫자 · 문구 틀)을 담는 모델. 업무 상수는 코드가 아니라 설정 표(시드)에서 읽음."""
from dataclasses import dataclass

from app.domain.credential_rules import AttemptPolicy, PinLockStep, parse_lock_steps


@dataclass(frozen=True)
class ConfigSnapshot:
    """설정 표 한 번 읽은 값 묶음."""

    values: dict[str, str]

    def text(self, key: str) -> str:
        """문자열 값을 반환함. 키가 없으면 KeyError를 냄(설정 누락은 기동 · 요청 오류로 드러냄)."""
        if key not in self.values:
            raise KeyError(f"설정 표에 '{key}' 값이 없음")
        return self.values[key]

    def number(self, key: str) -> int:
        """정수 값을 반환함."""
        return int(self.text(key))

    def items(self, key: str, separator: str = ",") -> list[str]:
        """구분자로 나뉜 목록 값을 반환함."""
        return [part.strip() for part in self.text(key).split(separator) if part.strip()]

    def flag(self, key: str) -> bool:
        """참 · 거짓 값을 반환함."""
        return self.text(key).strip().lower() in {"true", "1", "yes", "on"}


@dataclass(frozen=True)
class RetentionPolicy:
    """보관 기간(일)."""

    codes_days: int
    sms_log_days: int
    outbox_sent_days: int
    outbox_failed_days: int
    processed_event_days: int


@dataclass(frozen=True)
class MemberPolicy:
    """회원 서비스 업무 정책 값."""

    utc_offset_hours: int
    couple_member_count: int
    sms_code_length: int
    sms_code_ttl_minutes: int
    sms_code_attempts: AttemptPolicy
    start_code_length: int
    start_code_ttl_hours: int
    start_code_attempts: AttemptPolicy
    child_device_code_ttl_minutes: int
    resend_daily_limit: int
    link_key_ttl_hours: int
    pending_delete_days: int
    pending_notice_before_hours: int
    pin_attempts: AttemptPolicy
    pin_lock_steps: list[PinLockStep]
    access_token_ttl_seconds: int
    refresh_token_ttl_days: int
    setup_token_ttl_seconds: int
    operator_token_ttl_seconds: int
    operator_login_attempts: AttemptPolicy
    rights_due_days: int
    rights_imminent_days: int
    outbox_max_attempts: int
    outbox_batch_size: int
    required_consent_types: list[str]
    optional_consent_types: list[str]
    start_notice_item: str
    nickname_candidates: list[str]
    always_hidden_notice: list[str]
    retention: RetentionPolicy

    @classmethod
    def from_snapshot(cls, s: ConfigSnapshot) -> "MemberPolicy":
        """설정 표 값으로 정책을 만듦. 빠진 키는 KeyError로 드러냄."""
        return cls(
            utc_offset_hours=s.number("service.utc_offset_hours"),
            couple_member_count=s.number("couple.member_count"),
            sms_code_length=s.number("verification.code_length"),
            sms_code_ttl_minutes=s.number("verification.ttl_minutes"),
            sms_code_attempts=AttemptPolicy(s.number("verification.max_failures"),
                                            s.number("verification.lock_minutes")),
            start_code_length=s.number("start_code.length"),
            start_code_ttl_hours=s.number("start_code.ttl_hours"),
            start_code_attempts=AttemptPolicy(s.number("start_code.max_failures"), s.number("start_code.lock_minutes")),
            child_device_code_ttl_minutes=s.number("child_device.code_ttl_minutes"),
            resend_daily_limit=s.number("resend.daily_limit"),
            link_key_ttl_hours=s.number("child_link.ttl_hours"),
            pending_delete_days=s.number("pending.delete_after_days"),
            pending_notice_before_hours=s.number("pending.notice_before_hours"),
            pin_attempts=AttemptPolicy(s.number("pin.consecutive_limit"), s.number("pin.lock_minutes")),
            pin_lock_steps=parse_lock_steps(s.text("pin.total_lock_steps")),
            access_token_ttl_seconds=s.number("token.access_ttl_seconds"),
            refresh_token_ttl_days=s.number("token.refresh_ttl_days"),
            setup_token_ttl_seconds=s.number("token.setup_ttl_seconds"),
            operator_token_ttl_seconds=s.number("token.operator_ttl_seconds"),
            operator_login_attempts=AttemptPolicy(s.number("operator.login_max_failures"),
                                                  s.number("operator.login_lock_minutes")),
            rights_due_days=s.number("rights.due_days"),
            rights_imminent_days=s.number("rights.imminent_days"),
            outbox_max_attempts=s.number("outbox.max_attempts"),
            outbox_batch_size=s.number("outbox.batch_size"),
            required_consent_types=s.items("consent.required_types"),
            optional_consent_types=s.items("consent.optional_types"),
            start_notice_item=s.text("visibility.start_notice_item"),
            nickname_candidates=s.items("nickname.candidates"),
            always_hidden_notice=s.items("visibility.always_hidden_notice", "|"),
            retention=RetentionPolicy(
                codes_days=s.number("retention.codes_days"),
                sms_log_days=s.number("retention.sms_log_days"),
                outbox_sent_days=s.number("retention.outbox_sent_days"),
                outbox_failed_days=s.number("retention.outbox_failed_days"),
                processed_event_days=s.number("retention.processed_event_days"),
            ),
        )


@dataclass(frozen=True)
class MessageTexts:
    """문자 · 화면 문구 틀(설정 표 'sms.template.*' · 'text.*')."""

    snapshot: ConfigSnapshot

    def template(self, kind: str) -> str:
        """문자 종류별 문구 틀을 반환함."""
        return self.snapshot.text(f"sms.template.{kind}")

    def value(self, key: str) -> str:
        """그 밖의 문구 값(앱 이름 · 링크 주소 틀 · 걸음 표현 등)을 반환함."""
        return self.snapshot.text(key)
