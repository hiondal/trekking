"""서비스 공통 도우미: 화면 문구, 아웃박스 사건 만들기, 통제 안내 · 문장 고르기."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.application.models.api import ControlNotice, ControlSourceStatus, DataAttribution
from app.application.models.records import OutboxRecord
from app.application.ports import RecommendationViewPort
from app.application.services.policy import CoursePolicy
from app.domain.control_rules import decide_control_status
from app.domain.entities import Course, ReasonSentence, SentenceKey, WeatherSnapshot
from app.domain.enums import ControlStatus, FitnessLevel, OutboxChannel, SentenceType
from app.domain.safety_rules import is_fire_caution_period
from app.domain.sentence_rules import template_sentence, usable_ai_sentence
from app.domain.walk_time_rules import interval_stats, usable_shelters


class Messages:
    """화면 문구(오류 문구표 · UI/UX 설계 문구와 같음). 누가 약한지 드러내는 말을 쓰지 않음."""

    REGION_REQUIRED = "걷고 싶은 지역을 골라 주세요"
    NO_MATCHING_COURSE = "이 지역에 지금 맞는 길이 없어요. 다른 지역을 골라 보세요"
    SEVERE_WARNING = "오늘은 쉬어 가요. 기상 특보가 있어요"
    WEATHER_UNAVAILABLE = "날씨를 못 불러와 기본 추천을 보여 드려요"
    WEATHER_EXPIRED = "오늘 날씨를 확인하지 못했어요. 출발 전에 기상청에서 확인해 주세요"
    WEATHER_CACHED = "{time} 기준 날씨예요"
    CONTROL_CONTROLLED = "지금은 통제 중인 길이에요. 다른 길을 골라 주세요"
    CONTROL_NOT_CONTROLLED = "{time} 기준 통제 소식이 없어요"
    CONTROL_UNVERIFIABLE = "통제 여부를 확인하지 못했어요. 출발 전에 공식 사이트를 확인해 주세요"
    COURSE_NOT_FOUND = "찾는 길이 없어요"
    SHELTER_NOT_FOUND = "찾는 쉼터가 없어요"
    REPORT_THANKS = "알려 주셔서 고마워요"
    INVALID_REQUEST = "요청 내용을 다시 확인해 주세요"
    PAST_DATE = "지난 날짜는 고를 수 없어요"
    UNKNOWN_FEATURE = "없는 기능이에요"
    SOURCE_NOT_IN_COURSE = "이 길의 통제 정보 출처가 아니에요"
    PHOTO_REQUIRED = "사진을 먼저 올려 주세요"
    VALIDATION_FAILED = "코스 정보에 모자란 곳이 있어요"
    FILE_TOO_LARGE = "경로 파일이 너무 커요"
    DEPENDENCY_UNAVAILABLE = "잠시 뒤 다시 해 주세요"
    DUPLICATE_COURSE = "같은 이름 · 구별 이름의 코스가 이미 있어요"


def new_event(
    event_type: str, payload: dict[str, Any], channel: OutboxChannel, now: datetime, schema_version: int = 1
) -> OutboxRecord:
    """아웃박스 한 줄을 만듦(사건 번호 UUID 새로 발급)."""
    return OutboxRecord(
        event_id=str(uuid.uuid4()),
        event_type=event_type,
        schema_version=schema_version,
        occurred_at=now,
        channel=channel,
        payload=payload,
    )


def iso(value: datetime | None) -> str | None:
    """UTC 시각을 ISO 8601 문자열로 바꿈(사건 본문용)."""
    return value.isoformat().replace("+00:00", "Z") if value is not None else None


def source_statuses(course: Course) -> list[ControlSourceStatus]:
    """코스 통제 출처 목록 → 화면 DTO."""
    return [
        ControlSourceStatus(
            source_type=s.source_type,
            agency_name=s.agency_name,
            last_success_at=s.last_success_at,
            official_site_url=s.official_site_url,
            check_method=s.check_method,
        )
        for s in course.control_sources
    ]


def control_notice(course: Course, now: datetime, policy: CoursePolicy) -> ControlNotice:
    """코스 통제 안내를 만듦. 상태는 저장값이 아니라 출처별 마지막 성공값으로 지금 다시 판정함."""
    status = decide_control_status(course.control_sources, now, policy.safety.stale_after_hours)
    if status == ControlStatus.CONTROLLED:
        message = Messages.CONTROL_CONTROLLED
    elif status == ControlStatus.UNVERIFIABLE:
        message = Messages.CONTROL_UNVERIFIABLE
    else:
        oldest = min(s.last_success_at for s in course.control_sources if s.last_success_at is not None)
        message = Messages.CONTROL_NOT_CONTROLLED.format(
            time=oldest.astimezone(policy.local_tz).strftime("%m월 %d일 %H시")
        )
    return ControlNotice(
        control_status=status,
        status_checked_at=course.control_status_checked_at,
        is_fire_caution_period=is_fire_caution_period(policy.local_today(now), policy.safety),
        sources=source_statuses(course),
        message=message,
    )


def attributions(course: Course) -> list[DataAttribution]:
    """출처 · 공공누리 표시 목록."""
    return [
        DataAttribution(
            kogl_type=lic.kogl_type,
            agency_name=lic.agency_name,
            dataset_name=lic.dataset_name,
            is_modified=lic.is_modified,
        )
        for lic in course.licenses
    ]


def course_template(course: Course, policy: CoursePolicy) -> str:
    """코스의 확인된 수치로 문장 틀을 만듦."""
    stats = interval_stats(course)
    return template_sentence(
        len(usable_shelters(course)), stats.average_minutes, int(policy.value("sentence_max_length"))
    )


def sentence_key_for(
    course: Course, snapshot: WeatherSnapshot | None, level: FitnessLevel, policy: CoursePolicy, now: datetime
) -> SentenceKey | None:
    """규칙 순서 카드 · 상세의 문장 조합 키. 날씨 저장값이 없거나 유효 시간이 지나면 None(문장 틀)."""
    if snapshot is None or (now - snapshot.saved_at).total_seconds() > int(policy.value("weather_valid_hours")) * 3600:
        return None
    return SentenceKey(course.course_id, snapshot.weather_band, policy.stage_of(level), snapshot.season)


def pick_sentence(
    course: Course,
    key: SentenceKey | None,
    sentences: dict[SentenceKey, ReasonSentence],
    entry_type: SentenceType | None,
    policy: CoursePolicy,
) -> tuple[str, SentenceType, str]:
    """카드 한 장의 문장 · 종류 · 까닭을 고름(카드별 폴백, 다른 카드 문장은 유지).

    반환값: (문장, 문장 종류, 까닭). 까닭은 AI 문장이면 'AI', 틀이면 E-9 틀 사유 · SENTENCE_MISSING ·
    COMPARISON_GROUP · VIEW_FALLBACK 중 하나임(측정 기록용).
    """
    max_length = int(policy.value("sentence_max_length"))
    if key is None:
        return course_template(course, policy), SentenceType.TEMPLATE, "VIEW_FALLBACK"
    stored = sentences.get(key)
    text = usable_ai_sentence(stored, entry_type, max_length)
    if text is not None:
        return text, SentenceType.AI, "AI"
    if entry_type == SentenceType.COMPARISON_TEMPLATE:
        return course_template(course, policy), SentenceType.COMPARISON_TEMPLATE, "COMPARISON_GROUP"
    if stored is not None and stored.template_reason is not None:
        return course_template(course, policy), SentenceType.TEMPLATE, stored.template_reason.value
    return course_template(course, policy), SentenceType.TEMPLATE, "SENTENCE_MISSING"


def load_sentences(views: RecommendationViewPort, keys: list[SentenceKey | None]) -> dict[SentenceKey, ReasonSentence]:
    """조합 키 목록의 문장 사본을 한 번에 읽음(None 키는 건너뜀)."""
    wanted = [k for k in keys if k is not None]
    return views.get_sentences(wanted) if wanted else {}
