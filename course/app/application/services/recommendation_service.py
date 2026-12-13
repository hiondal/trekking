"""메인 추천 조회 서비스(UFR-CRSE-010 · 020 · 030a · 030b · 040). AI 추천 서비스 · LLM 호출 0회."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application.models.api import RecommendationCard, RecommendationResponse, WeatherNotice
from app.application.models.common import DependencyUnavailableError
from app.application.models.records import ParentClaims
from app.application.ports import (
    ClockPort,
    ConfigPort,
    CourseRepositoryPort,
    MemberClientPort,
    OutboxPort,
    PhotoKeyPort,
    RecommendationViewPort,
    UnitOfWorkPort,
    WeatherCachePort,
)
from app.application.services.common import Messages, load_sentences, new_event, pick_sentence, sentence_key_for
from app.application.services.policy import CoursePolicy, load_policy
from app.application.services.weather_service import WeatherResolution, WeatherService
from app.domain.entities import Course, RecommendationView, SentenceKey, WalkingCondition
from app.domain.enums import FallbackReason, FitnessLevel, OrderSource, OutboxChannel, SentenceType, WeatherStatus
from app.domain.ranking_rules import rule_order
from app.domain.safety_rules import passes_safety_filter

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CoupleCondition:
    """메인 · 상세 · 담은 목록이 쓰는 부부 조건(S-1 결과 또는 기본 조건)."""

    pseudonym_id: str | None
    level: FitnessLevel
    region_code: str | None
    member_available: bool
    is_default: bool


def resolve_condition(
    member: MemberClientPort, couple_id: str, policy: CoursePolicy, default_region: bool
) -> CoupleCondition:
    """회원 S-1로 부부 조건을 읽고, 실패하면 기본 조건(가장 보수적 체력 단계)으로 대체함.

    인자: default_region이 True면 S-1 실패 때 설정 default_region_code를 씀(메인 기본 추천).
    """
    try:
        found: WalkingCondition = member.get_walking_condition(couple_id, float(policy.value("member_timeout_seconds")))
    except DependencyUnavailableError as exc:
        logger.warning("S-1 실패, 기본 조건 사용: %s", exc)
        region = str(policy.value("default_region_code")) if default_region else None
        return CoupleCondition(None, policy.most_conservative_level, region, False, True)
    level = found.weaker_fitness_level or policy.most_conservative_level
    is_default = found.weaker_fitness_level is None
    return CoupleCondition(found.pseudonym_id, level, found.region_code, True, is_default)


class RecommendationService:
    """메인 추천 카드를 만듦.

    부부 조건은 MemberClientPort, 날씨는 WeatherService, 추천 사본은 RecommendationViewPort에서 읽음.
    순서 · 제외 판단은 도메인 규칙만 씀(AI 미사용). 구현체 생성은 하지 않음.
    """

    def __init__(
        self,
        member: MemberClientPort,
        courses: CourseRepositoryPort,
        weather: WeatherService,
        weather_cache: WeatherCachePort,
        views: RecommendationViewPort,
        photos: PhotoKeyPort,
        outbox: OutboxPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._member, self._courses, self._weather, self._weather_cache = member, courses, weather, weather_cache
        self._views, self._photos, self._outbox, self._uow = views, photos, outbox, uow
        self._clock, self._config = clock, config

    def _weather_notice(self, resolution: WeatherResolution, policy: CoursePolicy) -> WeatherNotice:
        snap = resolution.snapshot
        message: str | None = None
        if resolution.status == WeatherStatus.UNAVAILABLE:
            message = Messages.WEATHER_UNAVAILABLE
        elif resolution.status == WeatherStatus.EXPIRED:
            message = Messages.WEATHER_EXPIRED
        elif snap is not None:
            message = Messages.WEATHER_CACHED.format(time=snap.base_time.astimezone(policy.local_tz).strftime("%H시"))
        if resolution.status in (WeatherStatus.UNAVAILABLE,) or snap is None:
            return WeatherNotice(weather_status=resolution.status, has_severe_warning=False, message=message)
        return WeatherNotice(
            weather_status=resolution.status,
            weather_band=snap.weather_band if resolution.status != WeatherStatus.EXPIRED else None,
            season=snap.season,
            base_time=snap.base_time,
            has_severe_warning=snap.has_severe_warning,
            warning_types=list(snap.warning_types),
            message=message,
        )

    def _view_order(
        self,
        view: RecommendationView | None,
        safe: dict[str, Course],
        current_version: int,
        now: datetime,
        policy: CoursePolicy,
    ) -> tuple[list[tuple[Course, SentenceKey | None, SentenceType | None]] | None, FallbackReason | None]:
        """추천 사본이 쓸 만하면 사본 순서(안전 필터 통과 코스만), 아니면 (None, 대체 까닭)."""
        if view is None:
            return None, FallbackReason.VIEW_MISSING
        if now - view.computed_at > timedelta(hours=int(policy.value("view_stale_hours"))):
            return None, FallbackReason.VIEW_STALE
        if view.candidate_version < current_version:
            return None, FallbackReason.CANDIDATE_VERSION_OLD
        ordered: list[tuple[Course, SentenceKey | None, SentenceType | None]] = [
            (safe[e.course_id], e.sentence_key, e.sentence_type)
            for e in sorted(view.entries, key=lambda e: e.rank)
            if e.course_id in safe
        ]
        return ordered, None

    def get_recommendations(self, claims: ParentClaims) -> RecommendationResponse:
        """메인 추천 카드(최대 설정 max_cards장)를 돌려줌.

        방법: S-1 조건 → 지역 코스 안전 필터 → 날씨(Cache-Aside) → 추천 사본 또는 규칙 순서 → 카드별 문장.
        부수효과: 측정 사건 MainRecommendationMeasured 적재(가명 번호 · 순위 · 문장 종류 · 까닭, 이름 · 전화번호 없음),
        기상청을 부른 경우 날씨 저장값 갱신.
        """
        policy = load_policy(self._config)
        condition = resolve_condition(self._member, claims.couple_id, policy, default_region=True)
        if condition.region_code is None:
            return RecommendationResponse(
                status="REGION_REQUIRED",
                is_default_recommendation=condition.is_default,
                message=Messages.REGION_REQUIRED,
            )
        region = condition.region_code
        now = self._clock.now()
        today = policy.local_today(now)
        with self._uow.transaction():
            region_courses = self._courses.list_by_region(region)
            current_version = self._weather_cache.get_candidate_version(region)
            view = (
                self._views.get_view(condition.pseudonym_id, region)
                if condition.member_available and condition.pseudonym_id
                else None
            )
        safe = {
            c.course_id: c
            for c in region_courses
            if passes_safety_filter(c, condition.level, now, today, policy.safety)
        }
        resolution = self._weather.resolve_for_main(region, policy)
        notice = self._weather_notice(resolution, policy)

        fallback: FallbackReason | None
        if not condition.member_available:
            ordered, fallback = None, FallbackReason.MEMBER_UNAVAILABLE
        else:
            ordered, fallback = self._view_order(view, safe, current_version, now, policy)
        if ordered is None:
            ordered = [
                (c, sentence_key_for(c, resolution.snapshot, condition.level, policy, now), None)
                for c in rule_order(
                    list(safe.values()), condition.level, policy.safety.fitness_weights, policy.safety.slope_rank
                )
            ]
            source = OrderSource.RULE_FALLBACK
        else:
            source = OrderSource.AI_VIEW
        ordered = ordered[: int(policy.value("max_cards"))]

        with self._uow.transaction():
            sentences = load_sentences(self._views, [key for _, key, _ in ordered])
            cards, measured = [], []
            for rank, (course, key, entry_type) in enumerate(ordered, start=1):
                text, sentence_type, reason = pick_sentence(course, key, sentences, entry_type, policy)
                cards.append(
                    RecommendationCard(
                        rank=rank,
                        course_id=course.course_id,
                        course_name=course.course_name,
                        distinguishing_name=course.distinguishing_name,
                        photo_url=self._photos.public_url(course.photo_keys[0]) if course.photo_keys else None,
                        reason_sentence=text,
                        sentence_type=sentence_type,
                        like_count=course.like_count,
                    )
                )
                measured.append(
                    {
                        "rank": rank,
                        "course_id": course.course_id,
                        "sentence_type": sentence_type.value,
                        "reason": reason,
                    }
                )
            payload = {
                "pseudonym_id": condition.pseudonym_id,
                "region_code": region,
                "order_source": source.value,
                "fallback_reason": fallback.value if fallback else None,
                "is_default_recommendation": condition.is_default,
                "cards": measured,
            }
            self._outbox.append(new_event("MainRecommendationMeasured", payload, OutboxChannel.SERVICE_EVENT, now))

        message: str | None = None
        status = "RECOMMENDED"
        if not cards:
            status, message = "NO_MATCHING_COURSE", Messages.NO_MATCHING_COURSE
        elif notice.has_severe_warning:
            message = Messages.SEVERE_WARNING
        return RecommendationResponse(
            status=status,
            region_code=region,
            region_name=policy.region_label(region),
            order_source=source,
            fallback_reason=fallback,
            is_default_recommendation=condition.is_default,
            message=message,
            weather=notice,
            cards=cards,
        )
