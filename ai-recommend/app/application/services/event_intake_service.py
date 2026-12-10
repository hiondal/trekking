"""사건 입구(E-1 ~ E-6) · 수동 재계산 접수 · 부부 추천 결과 삭제(E-2 3분류) 흐름."""
import logging

from app.application.models import (
    CoupleConsentWithdrawnEvent,
    CoupleProfileChangedEvent,
    CourseCandidatesPublishedEvent,
    CourseLikedEvent,
    EventEnvelope,
    HandleOutcome,
    OutboxRecord,
    OutingFinishedEvent,
    RecommendationDeletedEvent,
    RecomputeAcceptedResponse,
    RecomputeJob,
    RecomputeJobType,
    RecomputeRequest,
    RecomputeTarget,
    WeatherBandChangedEvent,
    new_envelope_fields,
)
from app.application.ports import (
    ClockPort,
    OutboxPort,
    ProcessedEventPort,
    RecommendRepositoryPort,
    RecomputeQueuePort,
    SentenceRepositoryPort,
    UnitOfWorkPort,
)
from app.domain import recommend_rules
from app.domain.entities import CoupleInput, SentenceKey, WalkRecord

logger = logging.getLogger(__name__)


class EventIntakeService:
    """받은 사건을 반영하고 필요한 재계산 · 문장 작업을 대기열에 넣음.

    반영 + 처리한 사건 기록(+ E-8 아웃박스)은 한 트랜잭션으로 묶고, 대기열 넣기는 커밋 뒤에 함
    (대기열은 트랜잭션과 묶이지 않으므로 롤백 뒤 남은 작업은 작업자 멱등으로 흡수).
    구현체 생성은 하지 않으며 조립은 app/bootstrap.py가 담당함.
    """

    def __init__(self, processed: ProcessedEventPort, recommend_repo: RecommendRepositoryPort,
                 sentence_repo: SentenceRepositoryPort, queue: RecomputeQueuePort, outbox: OutboxPort,
                 uow: UnitOfWorkPort, clock: ClockPort) -> None:
        self.processed = processed
        self.recommend_repo = recommend_repo
        self.sentence_repo = sentence_repo
        self.queue = queue
        self.outbox = outbox
        self.uow = uow
        self.clock = clock

    def handle_event(self, event: EventEnvelope) -> HandleOutcome:
        """사건 1건을 처리함.

        방법: 처리한 사건이면 건너뜀 → 사건 종류별 반영(트랜잭션) → 커밋 뒤 재계산 작업 넣기.
        예외: 모르는 사건 형식 · 철회 종류는 ValueError(처리 실패 → 재전달 → 실패 대기열).
        """
        if self.processed.is_processed(event.event_id):
            return HandleOutcome.SKIPPED_DUPLICATE
        if isinstance(event, CoupleProfileChangedEvent):
            return self._apply_profile(event)
        if isinstance(event, CoupleConsentWithdrawnEvent):
            return self._withdraw_couple(event)
        if isinstance(event, CourseCandidatesPublishedEvent):
            return self._apply_candidates(event)
        if isinstance(event, WeatherBandChangedEvent):
            return self._apply_weather_band(event)
        if isinstance(event, OutingFinishedEvent):
            record = WalkRecord(outing_id=str(event.outing_id), pseudonym_id=event.pseudonym_id,
                                course_id=str(event.course_id), completed_to_end=event.completed_to_end,
                                rest_count=event.rest_count, liked=False)
            return self._apply_walk(record, event)
        if isinstance(event, CourseLikedEvent):
            record = WalkRecord(outing_id=str(event.outing_id), pseudonym_id=event.pseudonym_id,
                                course_id=str(event.course_id), completed_to_end=None, rest_count=None, liked=True)
            return self._apply_walk(record, event)
        raise ValueError(f"처리할 수 없는 사건 종류: {event.event_type}")

    def request_recompute(self, request: RecomputeRequest, request_id: str) -> RecomputeAcceptedResponse:
        """운영 도구의 수동 재계산을 접수함.

        반환값: 대상 부부 수 · 넣은 작업 수.
        예외: 대기열 실패는 AiRecommendError(QUEUE_UNAVAILABLE, 503).
        """
        if request.target_type == "REGION":
            targets = self.recommend_repo.list_recompute_targets(request.region, None)
        else:
            targets = self.recommend_repo.list_recompute_targets(request.region, request.pseudonym_id)
        accepted = self._enqueue_couple_jobs(targets)
        logger.info("재계산 접수 request_id=%s target_type=%s reason=%s by=%s jobs=%d", request_id,
                    request.target_type, request.reason, request.requested_by, accepted)
        return RecomputeAcceptedResponse(
            request_id=request_id, target_type=request.target_type,
            target_couple_count=len({target.pseudonym_id for target in targets}), accepted_job_count=accepted,
            accepted_at=self.clock.now())

    def _apply_profile(self, event: CoupleProfileChangedEvent) -> HandleOutcome:
        """E-1: 늦게 온 판 · 철회 이전 동의 판은 버리고, 새 판이면 부부 입력을 저장함(EV-1)."""
        stage = recommend_rules.fitness_stage(event.weaker_fitness_level)
        with self.uow.transaction():
            order = self.recommend_repo.find_profile_order(event.pseudonym_id)
            apply = recommend_rules.should_apply_profile(event.profile_version, order.stored_profile_version,
                                                         event.consent_version, order.withdrawn_consent_version)
            if apply:
                self.recommend_repo.save_couple_input(CoupleInput(
                    pseudonym_id=event.pseudonym_id, weaker_fitness_level=stage, age_band=event.age_band,
                    region_code=event.region_code, consent_version=event.consent_version,
                    profile_version=event.profile_version))
            self.processed.mark_processed(event.event_id, event.event_type)
        if not apply:
            return HandleOutcome.SKIPPED_STALE
        self._enqueue_couple_jobs(self.recommend_repo.list_recompute_targets(None, event.pseudonym_id))
        return HandleOutcome.APPLIED

    def _withdraw_couple(self, event: CoupleConsentWithdrawnEvent) -> HandleOutcome:
        """E-2: 철회 종류별 3갈래(DA-13).

        ALL → 부부 5개 표 삭제 + 철회 기록 + E-8(한 트랜잭션),
        WALK_HISTORY → 걷기 이력만 삭제 + 이력 판 + 1, 커밋 뒤 그 부부 재계산(철회 기록 · E-8 없음),
        NONE → 처리한 사건만 기록.
        """
        scope = recommend_rules.decide_withdrawal_scope(event.withdrawal_type)
        if scope == recommend_rules.SCOPE_ALL:
            with self.uow.transaction():
                self.recommend_repo.delete_couple_data(event.pseudonym_id, event.consent_version)
                now = self.clock.now()
                deleted = RecommendationDeletedEvent(
                    **new_envelope_fields("RecommendationDeleted", now), pseudonym_id=event.pseudonym_id,
                    deleted_at=now, cause_event_id=event.event_id)
                self.outbox.append(OutboxRecord.from_event(deleted))
                self.processed.mark_processed(event.event_id, event.event_type)
            return HandleOutcome.APPLIED
        if scope == recommend_rules.SCOPE_WALK_HISTORY:
            with self.uow.transaction():
                self.recommend_repo.delete_walk_history(event.pseudonym_id)
                self.processed.mark_processed(event.event_id, event.event_type)
            self._enqueue_couple_jobs(self.recommend_repo.list_recompute_targets(None, event.pseudonym_id))
            return HandleOutcome.APPLIED
        with self.uow.transaction():
            self.processed.mark_processed(event.event_id, event.event_type)
        return HandleOutcome.APPLIED

    def _apply_candidates(self, event: CourseCandidatesPublishedEvent) -> HandleOutcome:
        """E-3: 더 새 후보 판일 때만 지역 후보를 통째 교체하고, 그 지역 부부 · 문장 작업을 넣음."""
        with self.uow.transaction():
            current = self.recommend_repo.get_candidate_version(event.region_code)
            apply = current is None or event.candidate_version > current
            if apply:
                self.recommend_repo.replace_candidates(
                    event.region_code, [candidate.to_domain() for candidate in event.candidates],
                    event.candidate_version)
            self.processed.mark_processed(event.event_id, event.event_type)
        if not apply:
            return HandleOutcome.SKIPPED_STALE
        self._enqueue_couple_jobs(self.recommend_repo.list_recompute_targets(event.region_code, None))
        self._enqueue_sentence_jobs(self.sentence_repo.find_keys_to_regenerate(event.region_code))
        return HandleOutcome.APPLIED

    def _apply_weather_band(self, event: WeatherBandChangedEvent) -> HandleOutcome:
        """E-4: 더 새 기준 시각일 때만 날씨 구간을 바꾸고, 문장 없는 새 조합 키 작업을 넣음."""
        with self.uow.transaction():
            updated = self.recommend_repo.save_weather_band(event.region_code, event.weather_band, event.season,
                                                            event.base_time)
            self.processed.mark_processed(event.event_id, event.event_type)
        if not updated:
            return HandleOutcome.SKIPPED_STALE
        self._enqueue_couple_jobs(self.recommend_repo.list_recompute_targets(event.region_code, None))
        self._enqueue_sentence_jobs(self.sentence_repo.find_missing_keys(event.region_code, event.weather_band,
                                                                         event.season))
        return HandleOutcome.APPLIED

    def _apply_walk(self, record: WalkRecord, event: EventEnvelope) -> HandleOutcome:
        """E-5 · E-6: 부부 입력이 있을 때만 걷기 이력을 저장하고 그 부부를 재계산함(NFR-C07)."""
        with self.uow.transaction():
            saved = self.recommend_repo.record_walk(record)
            self.processed.mark_processed(event.event_id, event.event_type)
        if not saved:
            return HandleOutcome.SKIPPED_NO_INPUT
        self._enqueue_couple_jobs(self.recommend_repo.list_recompute_targets(None, record.pseudonym_id))
        return HandleOutcome.APPLIED

    def _enqueue_couple_jobs(self, targets: list[RecomputeTarget]) -> int:
        """부부 · 지역별 재계산 작업을 넣고 넣은 수를 반환함."""
        for target in targets:
            self.queue.enqueue(RecomputeJob(job_type=RecomputeJobType.COUPLE_RECOMPUTE,
                                            pseudonym_id=target.pseudonym_id, region_code=target.region_code))
        return len(targets)

    def _enqueue_sentence_jobs(self, keys: list[SentenceKey]) -> int:
        """조합 키별 문장 작업을 넣고 넣은 수를 반환함."""
        for key in keys:
            self.queue.enqueue(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
        return len(keys)
