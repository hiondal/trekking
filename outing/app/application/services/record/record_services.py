"""기록 저장 · 결과 · 후기 · 사진 · 질문 답 · 좋아요 유스케이스(UFR-WALK-200 ~ 250, UFR-CRSE-130)."""

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.application.models.common import DependencyUnavailableError, OutingError, ParentClaims, invalid, not_found
from app.application.models.events import (
    COURSE_LIKED,
    OUTING_FINISHED,
    PHOTO_POSTED,
    REVIEW_POSTED,
    SURVEY_ANSWERED,
)
from app.application.models.record import (
    CourseLikeResponse,
    OutingResultResponse,
    PhotoRegisterRequest,
    PhotoRegisterResponse,
    PhotoUploadKeyRequest,
    PhotoUploadKeyResponse,
    RecordPendingResponse,
    ReviewUpsertRequest,
    ReviewUpsertResponse,
    SurveyAnswerRequest,
    SurveyAnswerResponse,
)
from app.application.ports import (
    CheerRepositoryPort,
    ClockPort,
    ConfigPort,
    OutboxPort,
    OutingRepositoryPort,
    PhotoStoragePort,
    ProcessedEventPort,
    RecordRepositoryPort,
    SchedulePort,
    UnitOfWorkPort,
)
from app.application.services import config_keys as ck
from app.application.services.support import inner_event, new_id, push_to, service_event
from app.domain.entities import kst_date
from app.domain.record.entities import OutingRecord, Photo, Review, SurveyAnswer
from app.domain.record.photo_rules import can_issue_upload_key, photo_key
from app.domain.record.survey_rules import reason_allowed
from app.domain.walk.entities import ScheduleJob
from app.domain.walk.enums import FinishType, NotificationType, ParticipantStatus, ScheduleKind
from app.domain.walk.finish_rules import merge_measured
from app.domain.walk.outing_rules import is_closed

logger = logging.getLogger(__name__)


def owned_record(records: RecordRepositoryPort, claims: ParentClaims, outing_id: str) -> OutingRecord:
    """내 부부 기록(없거나 다른 부부, 참여자 아니면 404)."""
    record = records.get(outing_id)
    if record is None or record.couple_id != claims.couple_id or claims.person_id not in record.person_ids:
        raise not_found()
    return record


@dataclass
class RecordSaveService:
    """WalkEnded · WalkStopped 소비: 기록 저장 + 질문 다시 알림 예약 + E-5 OutingFinished(한 트랜잭션)."""

    uow: UnitOfWorkPort
    processed: ProcessedEventPort
    outings: OutingRepositoryPort
    records: RecordRepositoryPort
    cheers: CheerRepositoryPort
    schedules: SchedulePort
    outbox: OutboxPort
    config: ConfigPort
    clock: ClockPort

    def handle(self, event: dict[str, Any]) -> bool:
        """처음 처리면 True, 이미 처리했으면 False."""
        now = self.clock.now()
        event_id = str(event["event_id"])
        with self.uow.transaction():
            if self.processed.is_processed(event_id):
                return False
            outing = self.outings.get(str(event["outing_id"]))
            if outing is None or outing.ended_at is None:
                self.processed.mark_processed(event_id, str(event["event_type"]), now)
                return True
            values = merge_measured([p.measured for p in outing.participants])
            finished = [p for p in outing.participants if p.finish_type is not None]
            finish_type = (
                FinishType.ARRIVAL
                if any(p.finish_type == FinishType.ARRIVAL for p in finished)
                else FinishType.MIDWAY
                if any(p.finish_type == FinishType.MIDWAY for p in finished)
                else FinishType.NO_RESPONSE
            )
            started = outing.started_at or outing.requested_at
            record = OutingRecord(
                outing_id=outing.outing_id,
                couple_id=outing.couple_id,
                pseudonym_id=outing.pseudonym_id,
                person_ids=tuple(p.person_id for p in outing.participants),
                course_id=outing.course_id,
                course_name=outing.course_name,
                outing_date=kst_date(started),
                started_at=started,
                ended_at=outing.ended_at,
                values=values,
                finish_type=finish_type,
                completed_to_end=bool(event.get("completed_to_end", False)),
                location_visible_person_ids=tuple(
                    p.person_id for p in outing.participants if p.location_visible_to_partner
                ),
            )
            if self.records.add(record):
                minutes = self.config.get_snapshot([ck.SURVEY_REMINDER_MINUTES]).int_value(ck.SURVEY_REMINDER_MINUTES)
                for p in outing.participants:
                    if p.status in (ParticipantStatus.FINISHED, ParticipantStatus.STOPPED):
                        self.schedules.add(
                            ScheduleJob(
                                new_id(),
                                ScheduleKind.SURVEY_REMINDER,
                                outing.outing_id,
                                outing.ended_at + timedelta(minutes=minutes),
                                person_id=p.person_id,
                            )
                        )
                self.outbox.append(
                    service_event(
                        OUTING_FINISHED,
                        {
                            "outing_id": outing.outing_id,
                            "couple_id": outing.couple_id,
                            "pseudonym_id": outing.pseudonym_id,
                            "course_id": outing.course_id,
                            "completed_to_end": record.completed_to_end,
                            "rest_count": int(event.get("rest_count", values.rest_count or 0)),
                            "opened_cheer_count": len(self.cheers.opened_in_outing(outing.outing_id)),
                            "outing_date": record.outing_date.isoformat(),
                        },
                        now,
                    )
                )
            self.processed.mark_processed(event_id, str(event["event_type"]), now)
        return True


@dataclass
class RecordQueryService:
    """나들이 결과 조회(UFR-WALK-200)."""

    outings: OutingRepositoryPort
    records: RecordRepositoryPort
    config: ConfigPort

    def result(self, claims: ParentClaims, outing_id: str) -> tuple[int, OutingResultResponse | RecordPendingResponse]:
        """기록이 있으면 200, 저장 전이면 202 SAVING.

        나들이가 아직 안 닫혔으면(배우자가 걷는 중) 기록이 만들어질 수 없으므로 '저장 중' 대신 배우자를 기다린다고 알림.
        닫힘은 배우자 마침 또는 무응답 확인 · 중단 예약(InactivityCheckService)으로 일어남.
        """
        record = self.records.get(outing_id)
        if record is None:
            outing = self.outings.get(outing_id)
            if outing is None or outing.couple_id != claims.couple_id or outing.participant(claims.person_id) is None:
                raise not_found()
            retry = self.config.get_snapshot([ck.RESULT_RETRY_AFTER_SECONDS]).int_value(ck.RESULT_RETRY_AFTER_SECONDS)
            message = "기록을 저장하고 있어요" if is_closed(outing) else "배우자가 마칠 때까지 기다려요"
            return 202, RecordPendingResponse(retry_after_seconds=retry, message=message)
        if record.couple_id != claims.couple_id or claims.person_id not in record.person_ids:
            raise not_found()
        notice = "걷는 동안 배우자에게 위치가 보였어요" if record.location_visible_person_ids else None
        return 200, OutingResultResponse(
            outing_id=record.outing_id,
            course_id=record.course_id,
            course_name=record.course_name,
            outing_date=record.outing_date,
            walked_minutes=record.values.walked_minutes,
            distance_meters=record.values.distance_meters,
            rest_count=record.values.rest_count,
            finish_type=record.finish_type,
            completed_to_end=record.completed_to_end,
            location_visible_notice=notice,
        )


@dataclass
class ReviewService:
    """후기 쓰기 · 고치기(받는 사람 = 배우자)."""

    uow: UnitOfWorkPort
    records: RecordRepositoryPort
    outbox: OutboxPort
    clock: ClockPort

    def upsert(
        self, claims: ParentClaims, outing_id: str, request: ReviewUpsertRequest
    ) -> tuple[int, ReviewUpsertResponse]:
        """처음이면 201 + ReviewPosted, 있으면 200으로 고치고 포인트 사건 없음."""
        now = self.clock.now()
        with self.uow.transaction():
            record = owned_record(self.records, claims, outing_id)
            existing = self.records.find_review(outing_id, claims.person_id)
            recipient = record.partner_of(claims.person_id) or claims.person_id
            review = Review(
                review_id=existing.review_id if existing else new_id(),
                outing_id=outing_id,
                writer_id=claims.person_id,
                recipient_id=recipient,
                message=request.message,
                rating=request.rating,
                request_id=str(request.request_id),
                created_at=existing.created_at if existing else now,
                updated_at=now,
            )
            self.records.upsert_review(review)
            if existing is None:
                self.outbox.append(
                    inner_event(
                        REVIEW_POSTED,
                        {
                            "outing_id": outing_id,
                            "couple_id": record.couple_id,
                            "reason": "WALK_REVIEW",
                        },
                        now,
                    )
                )
        created = existing is None
        return (201 if created else 200), ReviewUpsertResponse(
            review_id=review.review_id,
            outing_id=outing_id,
            created=created,
            message="후기를 남겼어요" if created else "후기를 고쳤어요",
        )


@dataclass
class PhotoService:
    """사진 올리기 열쇠 · 등록(Valet Key)."""

    uow: UnitOfWorkPort
    records: RecordRepositoryPort
    storage: PhotoStoragePort
    outbox: OutboxPort
    config: ConfigPort
    clock: ClockPort

    def issue_upload_key(
        self, claims: ParentClaims, outing_id: str, request: PhotoUploadKeyRequest
    ) -> PhotoUploadKeyResponse:
        """최대 장수 · 크기 안이면 미리 서명 올리기 주소."""
        owned_record(self.records, claims, outing_id)
        snap = self.config.get_snapshot([ck.PHOTO_MAX_PER_OUTING, ck.PHOTO_MAX_BYTES, ck.PHOTO_UPLOAD_URL_TTL_SECONDS])
        count = len(self.records.photos(outing_id))
        if not can_issue_upload_key(
            count, snap.int_value(ck.PHOTO_MAX_PER_OUTING), request.file_size_bytes, snap.int_value(ck.PHOTO_MAX_BYTES)
        ):
            raise OutingError("PHOTO_LIMIT_EXCEEDED", "사진은 더 올릴 수 없어요", 409)
        key = photo_key(outing_id, request.photo_id)
        ttl = snap.int_value(ck.PHOTO_UPLOAD_URL_TTL_SECONDS)
        try:
            url = self.storage.upload_url(key, request.content_type, request.file_size_bytes, ttl)
        except DependencyUnavailableError as exc:
            raise OutingError("TEMPORARILY_UNAVAILABLE", "잠시 뒤 다시 올려 주세요", 503) from exc
        return PhotoUploadKeyResponse(
            photo_key=key, upload_url=url, expires_at=self.clock.now() + timedelta(seconds=ttl)
        )

    def register(self, claims: ParentClaims, outing_id: str, request: PhotoRegisterRequest) -> PhotoRegisterResponse:
        """파일이 있으면 사진 키 저장 + PhotoPosted(한 트랜잭션), 다시 등록은 건너뜀."""
        record = owned_record(self.records, claims, outing_id)
        expected = photo_key(outing_id, request.photo_id)
        if request.photo_key != expected:
            raise invalid("photo_key", "mismatch")
        try:
            size = self.storage.exists(expected)
        except DependencyUnavailableError as exc:
            raise OutingError("TEMPORARILY_UNAVAILABLE", "잠시 뒤 다시 올려 주세요", 503) from exc
        if size is None:
            raise OutingError("PHOTO_FILE_NOT_FOUND", "사진 파일을 찾을 수 없어요", 409)
        now = self.clock.now()
        with self.uow.transaction():
            added = self.records.add_photo(Photo(outing_id, request.photo_id, claims.person_id, expected, size, now))
            if added:
                self.outbox.append(
                    inner_event(
                        PHOTO_POSTED,
                        {
                            "outing_id": outing_id,
                            "couple_id": record.couple_id,
                            "reason": "PHOTO",
                        },
                        now,
                    )
                )
            count = len(self.records.photos(outing_id))
        return PhotoRegisterResponse(
            photo_id=request.photo_id, outing_id=outing_id, registered_count=count, message="사진을 남겼어요"
        )


@dataclass
class SurveyService:
    """나들이 뒤 질문 답(조회 창구 없음, NFR-C16) · 저녁 다시 알림."""

    uow: UnitOfWorkPort
    records: RecordRepositoryPort
    outings: OutingRepositoryPort
    schedules: SchedulePort
    outbox: OutboxPort
    clock: ClockPort

    def submit(self, claims: ParentClaims, outing_id: str, request: SurveyAnswerRequest) -> SurveyAnswerResponse:
        """첫 답만 저장 + 다시 알림 예약 취소 + 측정 사건(가명 번호만)."""
        if not reason_allowed(request.held_back, request.held_back_reason):
            raise invalid("held_back_reason", "only when held_back is true")
        now = self.clock.now()
        with self.uow.transaction():
            record = owned_record(self.records, claims, outing_id)
            answer = SurveyAnswer(
                outing_id,
                claims.person_id,
                request.skipped,
                now,
                request.walked_together_to_end,
                request.held_back,
                request.held_back_reason,
                request.satisfaction,
            )
            added = self.records.add_survey(answer)
            self.schedules.cancel(outing_id, ScheduleKind.SURVEY_REMINDER, person_id=claims.person_id)
            if added:
                self.outbox.append(
                    service_event(
                        SURVEY_ANSWERED,
                        {
                            "outing_id": outing_id,
                            "pseudonym_id": record.pseudonym_id,
                            "skipped": request.skipped,
                            "walked_together_to_end": request.walked_together_to_end,
                            "held_back": request.held_back,
                            "held_back_reason": request.held_back_reason,
                            "satisfaction": request.satisfaction,
                        },
                        now,
                    )
                )
        return SurveyAnswerResponse(first_answer_kept=not added, message="답해 주셔서 고마워요")

    def remind_due(self, limit: int) -> int:
        """만기 예약마다 답이 없는 사람에게만 다시 알림(다음 예약 없음)."""
        now = self.clock.now()
        with self.uow.transaction():
            jobs = self.schedules.fetch_due(ScheduleKind.SURVEY_REMINDER, now, limit)
            for job in jobs:
                person_id = job.person_id or ""
                if self.records.find_survey(job.outing_id, person_id) is None:
                    outing = self.outings.get(job.outing_id)
                    if outing is not None:
                        for item in push_to(outing, [person_id], NotificationType.SURVEY_REMINDER, now):
                            self.outbox.append(item)
                self.schedules.mark_done(job.job_id)
        return len(jobs)


@dataclass
class CourseLikeService:
    """'이 길 좋았어요'((사람, 코스) 1건 + E-6 CourseLiked)."""

    uow: UnitOfWorkPort
    records: RecordRepositoryPort
    outbox: OutboxPort
    clock: ClockPort

    def like(self, claims: ParentClaims, outing_id: str) -> tuple[int, CourseLikeResponse]:
        """처음이면 201 + 사건, 이미 눌렀으면 200."""
        now = self.clock.now()
        with self.uow.transaction():
            record = owned_record(self.records, claims, outing_id)
            created = self.records.add_like(claims.person_id, record.course_id, outing_id, now)
            if created:
                self.outbox.append(
                    service_event(
                        COURSE_LIKED,
                        {
                            "outing_id": outing_id,
                            "pseudonym_id": record.pseudonym_id,
                            "course_id": record.course_id,
                        },
                        now,
                    )
                )
        return (201 if created else 200), CourseLikeResponse(
            outing_id=outing_id,
            course_id=record.course_id,
            created=created,
            message="이 길이 좋았다고 남겼어요" if created else "이미 남기셨어요",
        )
