"""알림 문구 틀(사람을 가리키는 말 · 위치 · 체력 정보 없음)."""

from app.domain.walk.enums import NotificationType

TEMPLATES: dict[NotificationType, str] = {
    NotificationType.PARTNER_JOIN_REQUESTED: "함께 걷기 요청이 왔어요",
    NotificationType.PARTNER_JOINED: "배우자가 함께 걷기에 참여했어요",
    NotificationType.OUTING_STARTED: "두 분이 함께 걷기를 시작했어요",
    NotificationType.REST_ALERT: "쉬어 갈 곳이 가까워요. 잠깐 쉬어 가요",
    NotificationType.REST_ALERT_REMINDER: "쉬어 가자는 알림을 아직 못 보셨어요",
    NotificationType.REST_SIGNAL: "우리 쉬어 가요",
    NotificationType.REST_CHEER_OPENED: "자녀 응원이 도착했어요",
    NotificationType.POSITION_CORRECTED: "배우자 위치를 새로 받았어요",
    NotificationType.STILL_WALKING_CHECK: "아직 걷고 계세요?",
    NotificationType.OUTING_FINISHED: "나들이를 마쳤어요",
    NotificationType.SURVEY_REMINDER: "오늘 나들이는 어떠셨어요?",
    NotificationType.PARTNER_DEVICE_UNREACHABLE: "상대 휴대폰을 확인할 수 없어요",
}


def render(kind: NotificationType) -> str:
    """알림 종류의 기본 문구."""
    return TEMPLATES[kind]


def rest_signal_message(distance_to_rest_meters: int | None) -> str:
    """'우리 쉼' 문구(거리 없으면 기본 문구)."""
    if distance_to_rest_meters is None:
        return TEMPLATES[NotificationType.REST_SIGNAL]
    return f"쉼터까지 약 {distance_to_rest_meters}m, 우리 쉬어 가요"
