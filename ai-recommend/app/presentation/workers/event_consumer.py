"""EventConsumer: 구독 대기열(E-1 ~ E-6) 메시지를 사건 DTO로 바꿔 사건 입구 서비스에 넘김."""
import logging
from typing import Any

from app.application.models import (
    CoupleConsentWithdrawnEvent,
    CoupleProfileChangedEvent,
    CourseCandidatesPublishedEvent,
    CourseLikedEvent,
    EventEnvelope,
    HandleOutcome,
    OutingFinishedEvent,
    WeatherBandChangedEvent,
)
from app.application.services.event_intake_service import EventIntakeService

logger = logging.getLogger(__name__)

# 받는 사건 종류(event_type) → 구독 DTO. 받는 칸만 정의하고 나머지는 무시함
EVENT_TYPES: dict[str, type[EventEnvelope]] = {
    "CoupleProfileChanged": CoupleProfileChangedEvent,
    "CoupleConsentWithdrawn": CoupleConsentWithdrawnEvent,
    "CourseCandidatesPublished": CourseCandidatesPublishedEvent,
    "WeatherBandChanged": WeatherBandChangedEvent,
    "OutingFinished": OutingFinishedEvent,
    "CourseLiked": CourseLikedEvent,
}


def parse_event(body: dict[str, Any]) -> EventEnvelope:
    """원본 전달된 사건 본문을 DTO로 바꿈. 예외: 모르는 사건 종류 · 칸 오류면 ValueError(재전달 → 실패 대기열)."""
    event_type = str(body.get("event_type", ""))
    model = EVENT_TYPES.get(event_type)
    if model is None:
        raise ValueError(f"구독하지 않는 사건 종류: {event_type}")
    return model.model_validate(body)


class EventConsumer:
    """메시지 1건 = 사건 1건. 처리 결과와 무관하게 반영 · 건너뜀이면 ack(True), 예외면 재전달."""

    def __init__(self, intake: EventIntakeService) -> None:
        self.intake = intake

    def handle(self, body: dict[str, Any]) -> bool:
        """사건을 처리하고 ack 여부를 반환함."""
        event = parse_event(body)
        outcome: HandleOutcome = self.intake.handle_event(event)
        logger.info("사건 처리 event_type=%s event_id=%s outcome=%s", event.event_type, event.event_id, outcome.value)
        return True
