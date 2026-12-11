"""코스 상세 조회 서비스(UFR-CRSE-030a · 050). LLM 호출 0회, 확인 안 된 수치는 '미확인'으로 내림."""

from __future__ import annotations

from datetime import date

from app.application.models.api import (
    ConfirmedFacts,
    CourseDetailResponse,
    CourseSummary,
    GeoPointDto,
    MeasuredNumber,
    PassFeature,
    PassFeatureGuide,
    ShelterItem,
)
from app.application.models.common import CourseError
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
from app.application.services.common import (
    Messages,
    attributions,
    control_notice,
    load_sentences,
    new_event,
    pick_sentence,
    sentence_key_for,
)
from app.application.services.policy import CoursePolicy, load_policy
from app.application.services.recommendation_service import resolve_condition
from app.domain.entities import Course
from app.domain.enums import OutboxChannel, VerificationStatus
from app.domain.polyline import encode_polyline
from app.domain.shelter_rules import effective_check_status
from app.domain.walk_time_rules import expected_walk_minutes, interval_stats, toilet_count, usable_shelters


def pass_feature_guide(policy: CoursePolicy) -> PassFeatureGuide:
    """이용권 안내 블록(설정 표 pass_features · pass_guide_message)."""
    return PassFeatureGuide(
        message=str(policy.value("pass_guide_message")),
        features=[PassFeature(**f) for f in policy.value("pass_features")],
    )


class CourseDetailService:
    """코스 상세를 만듦. 부부 조건은 MemberClientPort(실패 시 가장 보수적 단계), 저장값만 읽음."""

    def __init__(
        self,
        member: MemberClientPort,
        courses: CourseRepositoryPort,
        weather_cache: WeatherCachePort,
        views: RecommendationViewPort,
        photos: PhotoKeyPort,
        outbox: OutboxPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._member, self._courses, self._weather_cache, self._views = member, courses, weather_cache, views
        self._photos, self._outbox, self._uow, self._clock, self._config = photos, outbox, uow, clock, config

    def _shelter_items(self, course: Course, policy: CoursePolicy, today: date) -> list[ShelterItem]:
        months = int(policy.value("shelter_recheck_months"))
        return [
            ShelterItem(
                shelter_id=s.shelter_id,
                shelter_type=s.shelter_type,
                name=s.name,
                order=s.order,
                location=GeoPointDto(lat=s.location.lat, lng=s.location.lng),
                is_off_course=s.is_off_course,
                access_walk_minutes=s.access_path.walk_minutes if s.access_path else None,
                last_checked_date=s.last_checked_date,
                check_status=effective_check_status(s, today, months),
                availability=s.availability,
                photo_urls=[self._photos.public_url(k) for k in s.photo_keys],
                access_description=s.access_path.description if s.access_path else None,
            )
            for s in sorted(course.shelters, key=lambda x: x.order)
        ]

    def get_detail(self, claims: ParentClaims, course_id: str) -> CourseDetailResponse:
        """코스 상세를 돌려줌.

        예외: 코스가 없으면 CourseError(COURSE_NOT_FOUND, 404).
        부수효과: 측정 사건 CourseDetailViewed 적재(가명 번호 · 코스 · 문장 종류).
        """
        policy = load_policy(self._config)
        condition = resolve_condition(self._member, claims.couple_id, policy, default_region=False)
        now = self._clock.now()
        today = policy.local_today(now)
        with self._uow.transaction():
            course = self._courses.get(course_id)
            if course is None:
                raise CourseError("COURSE_NOT_FOUND", Messages.COURSE_NOT_FOUND, 404)
            snapshot = self._weather_cache.get_snapshot(course.region_code)
            key = sentence_key_for(course, snapshot, condition.level, policy, now)
            sentences = load_sentences(self._views, [key])
            text, sentence_type, reason = pick_sentence(course, key, sentences, None, policy)
            payload = {
                "pseudonym_id": condition.pseudonym_id,
                "course_id": course.course_id,
                "sentence_type": sentence_type.value,
                "reason": reason,
            }
            self._outbox.append(new_event("CourseDetailViewed", payload, OutboxChannel.SERVICE_EVENT, now))

        stats = interval_stats(course)
        confirmed = VerificationStatus.CONFIRMED if stats.confirmed else VerificationStatus.UNCONFIRMED
        walk_value = (
            expected_walk_minutes(stats.total_standard_minutes, condition.level, policy.safety.fitness_weights)
            if stats.total_standard_minutes is not None
            else None
        )
        avg = round(stats.average_minutes, 1) if stats.average_minutes is not None else None
        summary = CourseSummary(
            distance_km=MeasuredNumber(value=course.distance_km, verification_status=course.distance_verification),
            expected_walk_minutes=MeasuredNumber(value=walk_value, verification_status=confirmed),
            ascent_level=course.ascent_level,
            stair_level=course.stair_level,
            reason_sentence=text,
            sentence_type=sentence_type,
            confirmed_facts=ConfirmedFacts(
                shelter_count=len(usable_shelters(course)),
                average_shelter_interval_minutes=MeasuredNumber(value=avg, verification_status=confirmed),
                max_shelter_interval_minutes=MeasuredNumber(value=stats.max_minutes, verification_status=confirmed),
                toilet_count=toilet_count(course),
                last_checked_date=course.checked_date,
            ),
        )
        return CourseDetailResponse(
            course_id=course.course_id,
            course_name=course.course_name,
            distinguishing_name=course.distinguishing_name,
            region_code=course.region_code,
            photo_urls=[self._photos.public_url(k) for k in course.photo_keys],
            route_polyline=encode_polyline(course.route_points),
            summary=summary,
            shelters=self._shelter_items(course, policy, today),
            control_notice=control_notice(course, now, policy),
            attributions=attributions(course),
            pass_feature_guide=pass_feature_guide(policy),
        )
