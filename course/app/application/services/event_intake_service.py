"""구독 사건 처리 서비스(E-2 · E-6 · E-7 · E-8 · E-9). 사건 번호로 중복 반영을 막음."""

from __future__ import annotations

import logging
from datetime import datetime
from enum import StrEnum
from typing import Any

from app.application.models.common import UnsupportedSchemaError
from app.application.ports import (
    ConfigPort,
    CourseRepositoryPort,
    InterestRepositoryPort,
    ProcessedEventPort,
    RecommendationViewPort,
    SavedCourseRepositoryPort,
    UnitOfWorkPort,
)
from app.application.services.policy import load_policy
from app.domain.entities import RankedEntry, ReasonSentence, RecommendationView, SentenceKey
from app.domain.enums import Season, SentenceType, TemplateReason, WeatherBand

logger = logging.getLogger(__name__)


class HandleOutcome(StrEnum):
    """사건 처리 결과(작업자 기록용)."""

    APPLIED = "APPLIED"
    SKIPPED_DUPLICATE = "SKIPPED_DUPLICATE"
    SKIPPED_STALE = "SKIPPED_STALE"
    IGNORED = "IGNORED"


def _dt(value: str) -> datetime:
    """ISO 8601 문자열(Z 포함)을 시간대 있는 시각으로 바꿈."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _sentence_key(raw: dict[str, Any]) -> SentenceKey:
    return SentenceKey(
        str(raw["course_id"]), WeatherBand(raw["weather_band"]), int(raw["stage"]), Season(raw["season"])
    )


class EventIntakeService:
    """구독 대기열에서 받은 사건을 코스 DB에 반영함.

    처리한 사건 번호는 ProcessedEventPort에 업무 반영과 같은 트랜잭션으로 적음. 구현체 생성은 하지 않음.
    """

    def __init__(
        self,
        processed: ProcessedEventPort,
        views: RecommendationViewPort,
        saved: SavedCourseRepositoryPort,
        interests: InterestRepositoryPort,
        courses: CourseRepositoryPort,
        uow: UnitOfWorkPort,
        config: ConfigPort,
    ):
        self._processed, self._views, self._saved, self._interests = processed, views, saved, interests
        self._courses, self._uow, self._config = courses, uow, config

    def handle_message(self, message: dict[str, Any]) -> HandleOutcome:
        """사건 한 건을 처리함(수신 핸들러 서명 통일, H-10).

        예외: 모르는 형식 판이면 UnsupportedSchemaError(확인하지 않고 다시 받게 둠 → 5회 뒤 DLQ),
        필수 칸이 없으면 KeyError · ValueError(같은 처리).
        """
        event_type = str(message["event_type"])
        handlers = {
            "CoupleConsentWithdrawn": self._on_consent_withdrawn,
            "CourseLiked": self._on_course_liked,
            "RecommendationComputed": self._on_recommendation_computed,
            "RecommendationDeleted": self._on_recommendation_deleted,
            "ReasonSentencePublished": self._on_sentence_published,
        }
        handler = handlers.get(event_type)
        if handler is None:
            logger.info("구독 대상 아닌 사건 무시: %s", event_type)
            return HandleOutcome.IGNORED
        supported = load_policy(self._config).value("supported_schema_versions")
        version = int(message["schema_version"])
        if version not in supported.get(event_type, []):
            raise UnsupportedSchemaError(f"{event_type} schema_version={version}")
        with self._uow.transaction():
            if not self._processed.try_mark(str(message["event_id"]), event_type):
                return HandleOutcome.SKIPPED_DUPLICATE
            return handler(message)

    def _on_consent_withdrawn(self, m: dict[str, Any]) -> HandleOutcome:
        """E-2: 철회 종류별 정리 대상(설정 withdrawal_cleanup_targets)대로 추천 사본 · 담은 길 · 관심 기록을 지움."""
        targets = set(load_policy(self._config).value("withdrawal_cleanup_targets")[str(m["withdrawal_type"])])
        if "VIEW" in targets:
            self._views.delete_views(str(m["pseudonym_id"]))
        if "SAVED" in targets:
            self._saved.delete_by_couple(str(m["couple_id"]))
        if "INTEREST" in targets:
            self._interests.delete_by_couple(str(m["couple_id"]))
        return HandleOutcome.APPLIED

    def _on_course_liked(self, m: dict[str, Any]) -> HandleOutcome:
        """E-6: 좋아요 수 +1(같은 사건 재전달은 사건 번호로 막힘)."""
        return HandleOutcome.APPLIED if self._courses.increment_like(str(m["course_id"])) else HandleOutcome.IGNORED

    def _on_recommendation_computed(self, m: dict[str, Any]) -> HandleOutcome:
        """E-7: 계산 시각이 더 새 것만 추천 사본에 저장함(늦게 온 옛 결과는 버림)."""
        view = RecommendationView(
            pseudonym_id=str(m["pseudonym_id"]),
            region_code=str(m["region_code"]),
            computed_at=_dt(str(m["computed_at"])),
            candidate_version=int(m["input_version"]["candidate_version"]),
            weight_version=str(m["weight_version"]),
            entries=[
                RankedEntry(
                    rank=int(r["rank"]),
                    course_id=str(r["course_id"]),
                    score=float(r["score"]),
                    sentence_key=_sentence_key(r["sentence_key"]),
                    sentence_type=SentenceType(r["sentence_type"]),
                )
                for r in m["rankings"]
            ],
        )
        return HandleOutcome.APPLIED if self._views.upsert_view_if_newer(view) else HandleOutcome.SKIPPED_STALE

    def _on_recommendation_deleted(self, m: dict[str, Any]) -> HandleOutcome:
        """E-8: 가명 번호의 추천 사본 중 삭제 시각 이전 계산분을 모두 지움."""
        self._views.delete_views(str(m["pseudonym_id"]), _dt(str(m["deleted_at"])))
        return HandleOutcome.APPLIED

    def _on_sentence_published(self, m: dict[str, Any]) -> HandleOutcome:
        """E-9: 같은 조합 키면 generated_at이 더 새 것만 문장 사본에 저장함."""
        reason = m.get("template_reason")
        sentence = ReasonSentence(
            key=_sentence_key(m["sentence_key"]),
            sentence=m.get("sentence"),
            sentence_type=SentenceType(m["sentence_type"]),
            template_reason=TemplateReason(reason) if reason else None,
            generated_at=_dt(str(m["generated_at"])),
        )
        return HandleOutcome.APPLIED if self._views.upsert_sentence_if_newer(sentence) else HandleOutcome.SKIPPED_STALE
