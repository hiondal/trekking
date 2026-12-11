"""추억 이력 · 상세 · 추억 지도 조회(UFR-WALK-260 ~ 290)."""

import logging
from dataclasses import dataclass
from datetime import timedelta

from app.application.models.common import DependencyUnavailableError, ParentClaims
from app.application.models.record import (
    CheerItem,
    MemoryCard,
    MemoryCheers,
    MemoryDetailResponse,
    MemoryRouteResponse,
    MemorySummaryResponse,
    PhotoItem,
    RestPlace,
    ReviewItem,
    RoutePoint,
)
from app.application.ports import (
    CheerRepositoryPort,
    ClockPort,
    ConfigPort,
    LocationStorePort,
    OutingRepositoryPort,
    PhotoStoragePort,
    PointLedgerPort,
    RecordRepositoryPort,
)
from app.application.services import config_keys as ck
from app.application.services.record.record_services import owned_record
from app.domain.cheerpoint.entities import Cheer
from app.domain.record.entities import MemorySource
from app.domain.record.memory_rules import cover_type, leave_memory_prompt, summary_line

logger = logging.getLogger(__name__)


def cheer_text(cheer: Cheer, phrases: dict[str, str]) -> str:
    """응원 문구(직접 쓴 한 줄 우선, 아니면 고른 문구)."""
    if cheer.message:
        return cheer.message
    return phrases.get(cheer.preset_phrase_id or "", "")


@dataclass
class MemoryQueryService:
    """추억 조회."""

    records: RecordRepositoryPort
    outings: OutingRepositoryPort
    cheers: CheerRepositoryPort
    points: PointLedgerPort
    storage: PhotoStoragePort
    location_store: LocationStorePort
    config: ConfigPort
    clock: ClockPort

    def summary(self, claims: ParentClaims, limit: int) -> MemorySummaryResponse:
        """누적 포인트 + 최근 추억 카드(대표 그림: 사진 → 후기 → 코스 사진)."""
        ttl = self.config.get_snapshot([ck.PHOTO_VIEW_URL_TTL_SECONDS]).int_value(ck.PHOTO_VIEW_URL_TTL_SECONDS)
        cards: list[MemoryCard] = []
        for record in self.records.list_by_couple(claims.couple_id, limit):
            photos = self.records.photos(record.outing_id)
            reviews = self.records.reviews(record.outing_id)
            source = MemorySource(
                record,
                photos[0].photo_key if photos else None,
                reviews[0].message if reviews else None,
                len(photos),
                len(reviews),
            )
            kind = cover_type(source)
            url = None
            if source.first_photo_key:
                try:
                    url = self.storage.view_url(source.first_photo_key, ttl)
                except DependencyUnavailableError:
                    url = None
            cards.append(
                MemoryCard(
                    outing_id=record.outing_id,
                    course_id=record.course_id,
                    course_name=record.course_name,
                    outing_date=record.outing_date,
                    cover_type=kind.value,  # type: ignore[arg-type]
                    cover_photo_url=url,
                    cover_text=source.first_review_message if kind.value == "REVIEW" else None,
                )
            )
        return MemorySummaryResponse(total_points=self.points.total(claims.couple_id), outings=cards)

    def detail(self, claims: ParentClaims, outing_id: str) -> MemoryDetailResponse:
        """기록 · 후기 · 사진 · 응원(수락한 분에게만 내용, 다른 분은 개수만) · 한 줄 요약."""
        record = owned_record(self.records, claims, outing_id)
        snap = self.config.get_snapshot([ck.PHOTO_VIEW_URL_TTL_SECONDS, ck.CHEER_PRESET_PHRASES])
        ttl = snap.int_value(ck.PHOTO_VIEW_URL_TTL_SECONDS)
        phrases = dict(snap.value(ck.CHEER_PRESET_PHRASES))
        reviews = self.records.reviews(outing_id)
        photo_rows = self.records.photos(outing_id)
        photos: list[PhotoItem] = []
        unavailable = False
        expires = self.clock.now() + timedelta(seconds=ttl)
        try:
            for p in photo_rows:
                photos.append(
                    PhotoItem(photo_id=p.photo_id, view_url=self.storage.view_url(p.photo_key, ttl), expires_at=expires)
                )
        except DependencyUnavailableError:
            photos, unavailable = [], True
        opened = self.cheers.opened_in_outing(outing_id)
        visible = [
            CheerItem(sender_title=c.sender_title, message=cheer_text(c, phrases), points=c.points)
            for c in opened
            if c.recipient_parent_id == claims.person_id
        ]
        return MemoryDetailResponse(
            outing_id=record.outing_id,
            course_id=record.course_id,
            course_name=record.course_name,
            outing_date=record.outing_date,
            walked_minutes=record.values.walked_minutes,
            distance_meters=record.values.distance_meters,
            rest_count=record.values.rest_count,
            finish_type=record.finish_type,
            summary_line=summary_line(record),
            reviews=[
                ReviewItem(
                    writer="ME" if r.writer_id == claims.person_id else "PARTNER", message=r.message, rating=r.rating
                )
                for r in reviews
            ],
            photos=photos,
            photos_unavailable=unavailable,
            cheers=MemoryCheers(visible_cheers=visible, hidden_cheer_count=len(opened) - len(visible)),
            leave_memory_prompt=leave_memory_prompt(len(reviews), len(photo_rows)),
        )

    def route(self, claims: ParentClaims, outing_id: str) -> MemoryRouteResponse:
        """본인 경로만(배우자 경로 없음). 보유 기간이 지나 지워졌으면 available=false."""
        owned_record(self.records, claims, outing_id)
        points = self.location_store.route(outing_id, claims.person_id)
        if not points:
            return MemoryRouteResponse(
                outing_id=outing_id, available=False, message="보유 기간이 지나 걸은 길이 지워졌어요"
            )
        places: list[RestPlace] = []
        for rest in self.outings.rests_of(outing_id, claims.person_id):
            nearest = min(points, key=lambda p: abs((p.recorded_at - rest.started_at).total_seconds()))
            places.append(RestPlace(rest_stop_id=rest.rest_stop_id, lat=nearest.lat, lng=nearest.lng))
        return MemoryRouteResponse(
            outing_id=outing_id,
            available=True,
            route=[RoutePoint(lat=p.lat, lng=p.lng) for p in points if not p.excluded_from_judgement],
            rest_places=places,
        )
