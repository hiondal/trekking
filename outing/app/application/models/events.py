"""사건 이름 · 외부 응답 변환 모델(S-2 · S-3)."""

from dataclasses import dataclass, field

OUTING_FINISHED = "OutingFinished"
COURSE_LIKED = "CourseLiked"
SURVEY_ANSWERED = "SurveyAnswered"
COUPLE_CONSENT_WITHDRAWN = "CoupleConsentWithdrawn"
REST_STARTED = "RestStarted"
WALK_ENDED = "WalkEnded"
WALK_STOPPED = "WalkStopped"
REVIEW_POSTED = "ReviewPosted"
PHOTO_POSTED = "PhotoPosted"
PUSH_REQUESTED = "PushRequested"
PUSH_FALLBACK = "PushFallback"


@dataclass(frozen=True)
class DepartureStatus:
    """S-2 출발 가능 여부 응답에서 나들이가 쓰는 값만."""

    allowed: bool
    block_reason: str | None
    current_bundle_version: int
    weather_warning: bool
    course_name: str | None


@dataclass(frozen=True)
class MemberNotificationProfile:
    """S-3 알림 대상 응답에서 나들이가 고정하는 값."""

    pseudonym_id: str
    device_tokens: dict[str, list[str]] = field(default_factory=dict)
    child_share_settings: dict[str, dict[str, list[str]]] = field(default_factory=dict)

    @property
    def person_ids(self) -> list[str]:
        """부부 두 분 사람 번호."""
        return list(self.device_tokens.keys())
