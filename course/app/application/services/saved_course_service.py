"""예정 코스(담은 길) 서비스(UFR-CRSE-060). 부부 단위로 담고 가까운 날 순으로 보여 줌."""
from __future__ import annotations

from datetime import date

from app.application.models.api import ControlAlert, SaveCourseResponse, SavedCourseItem, SavedCourseListResponse
from app.application.models.common import CourseError
from app.application.models.records import ParentClaims
from app.application.ports import (
    ClockPort,
    ConfigPort,
    CourseRepositoryPort,
    MemberClientPort,
    PhotoKeyPort,
    RecommendationViewPort,
    SavedCourseRepositoryPort,
    UnitOfWorkPort,
    WeatherCachePort,
)
from app.application.services.common import Messages, load_sentences, pick_sentence
from app.application.services.policy import load_policy
from app.application.services.recommendation_service import resolve_condition
from app.domain.control_rules import decide_control_status
from app.domain.entities import SavedCourse, SentenceKey
from app.domain.saved_course_rules import has_control_alert, is_past_date, sort_saved
from app.domain.weather_rules import is_snapshot_valid


class SavedCourseService:
    """코스 담기 · 담은 목록을 맡음. 문장은 저장 문장만 읽음(LLM 호출 0회)."""

    def __init__(
        self,
        saved: SavedCourseRepositoryPort,
        courses: CourseRepositoryPort,
        member: MemberClientPort,
        weather_cache: WeatherCachePort,
        views: RecommendationViewPort,
        photos: PhotoKeyPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._saved, self._courses, self._member, self._weather_cache = saved, courses, member, weather_cache
        self._views, self._photos, self._uow, self._clock, self._config = views, photos, uow, clock, config

    def save(self, claims: ParentClaims, course_id: str, planned_date: date | None) -> SaveCourseResponse:
        """코스를 담음(같은 코스는 한 건, 날짜 · 담은 시각만 바꿈).

        예외: 지난 날짜면 CourseError(PAST_DATE_NOT_ALLOWED, 400), 코스가 없으면 COURSE_NOT_FOUND(404).
        """
        policy = load_policy(self._config)
        now = self._clock.now()
        if is_past_date(planned_date, policy.local_today(now)):
            raise CourseError(
                "PAST_DATE_NOT_ALLOWED", Messages.PAST_DATE, 400, [{"field": "planned_date", "reason": "PAST_DATE"}]
            )
        with self._uow.transaction():
            if self._courses.get(course_id) is None:
                raise CourseError("COURSE_NOT_FOUND", Messages.COURSE_NOT_FOUND, 404)
            self._saved.upsert(SavedCourse(claims.couple_id, course_id, planned_date, now))
        return SaveCourseResponse(course_id=course_id, planned_date=planned_date, saved_at=now)

    def list_saved(self, claims: ParentClaims) -> SavedCourseListResponse:
        """담은 코스 목록(가까운 날 순 · 같은 날은 담은 순 · 날짜 없음은 아래).

        방법: 예정 날짜의 계절과 지역 날씨 저장값(유효 시간 안)으로 문장 조합 키를 만들고, 없으면 문장 틀.
        담은 뒤 통제 상태가 바뀐 코스는 지우지 않고 control_alert로 알림.
        """
        policy = load_policy(self._config)
        condition = resolve_condition(self._member, claims.couple_id, policy, default_region=False)
        now = self._clock.now()
        today = policy.local_today(now)
        valid_hours = int(policy.value("weather_valid_hours"))
        with self._uow.transaction():
            saved = sort_saved(self._saved.list_by_couple(claims.couple_id))
            courses = self._courses.get_many([s.course_id for s in saved])
            keys: dict[str, SentenceKey | None] = {}
            for item in saved:
                course = courses.get(item.course_id)
                if course is None:
                    continue
                snap = self._weather_cache.get_snapshot(course.region_code)
                if snap is None or not is_snapshot_valid(snap, now, valid_hours):
                    keys[item.course_id] = None
                    continue
                season = policy.season(item.planned_date or today)
                keys[item.course_id] = SentenceKey(course.course_id, snap.weather_band, policy.stage_of(condition.level),
                                                   season)
            sentences = load_sentences(self._views, list(keys.values()))
        items = []
        for item in saved:
            course = courses.get(item.course_id)
            if course is None:
                continue
            text, sentence_type, _ = pick_sentence(course, keys.get(item.course_id), sentences, None, policy)
            status = decide_control_status(course.control_sources, now, policy.safety.stale_after_hours)
            items.append(
                SavedCourseItem(
                    course_id=course.course_id,
                    course_name=course.course_name,
                    distinguishing_name=course.distinguishing_name,
                    photo_url=self._photos.public_url(course.photo_keys[0]) if course.photo_keys else None,
                    planned_date=item.planned_date,
                    saved_at=item.saved_at,
                    reason_sentence=text,
                    sentence_type=sentence_type,
                    like_count=course.like_count,
                    control_alert=ControlAlert(
                        has_alert=has_control_alert(course.control_status_changed_at, item.saved_at),
                        control_status=status,
                        status_changed_at=course.control_status_changed_at,
                    ),
                )
            )
        return SavedCourseListResponse(items=items)
