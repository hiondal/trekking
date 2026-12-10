"""대리등록 규칙: 등록 입력 확인 · 번호별 진행 판단 · 재발송 한도."""
from dataclasses import dataclass

from app.domain.entities import Person
from app.domain.enums import PersonStatus


@dataclass(frozen=True)
class RuleViolation:
    """규칙 위반 한 건(칸 이름 · 사유)."""

    field: str
    reason: str


def check_registration(parent_phones: list[str], child_phone: str, child_consent: bool,
                       parents_notified: bool) -> list[RuleViolation]:
    """두 분 번호 등록 입력의 업무 규칙(같은 번호 금지 · 동의 · 알림 확인)을 확인함."""
    violations: list[RuleViolation] = []
    if len(set(parent_phones)) != len(parent_phones):
        violations.append(RuleViolation("parents", "두 분 번호가 같아요"))
    if child_phone in parent_phones:
        violations.append(RuleViolation("child_phone_number", "자녀 번호와 부모님 번호가 같아요"))
    if not child_consent:
        violations.append(RuleViolation("child_phone_consent", "자녀 번호 수집 동의가 필요해요"))
    if not parents_notified:
        violations.append(RuleViolation("parents_notified", "부모님께 알렸는지 확인이 필요해요"))
    return violations


def is_already_registered(existing: Person | None) -> bool:
    """이미 등록된 번호면 그 번호 대리등록은 멈춤."""
    return existing is not None


def unconfirmed_people(people: list[Person]) -> list[Person]:
    """아직 문자 수신 확인을 하지 않은 분 목록을 반환함."""
    return [p for p in people if p.status == PersonStatus.AWAITING_SMS_CONFIRM]


def both_confirmed(people: list[Person], required_count: int) -> bool:
    """정해진 인원이 모두 문자 수신 확인을 마쳤는지 확인함."""
    confirmed = [p for p in people if p.status == PersonStatus.SMS_CONFIRMED]
    return len(people) == required_count and len(confirmed) == required_count


def resends_used_today(issued_today: int, first_issue_was_today: bool) -> int:
    """오늘 다시 보낸 횟수를 계산함(오늘 처음 보낸 1건은 재발송이 아님)."""
    return max(0, issued_today - (1 if first_issue_was_today else 0))


def remaining_resends(used: int, daily_limit: int) -> int:
    """오늘 남은 재발송 횟수를 반환함."""
    return max(0, daily_limit - used)
