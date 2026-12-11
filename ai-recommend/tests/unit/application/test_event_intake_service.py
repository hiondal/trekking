"""사건 입구(E-1 ~ E-6) · 수동 재계산 접수 · E-2 3분류."""
import uuid
from datetime import timedelta

import pytest

from app.application.models import (
    AiRecommendError,
    CoupleConsentWithdrawnEvent,
    CoupleProfileChangedEvent,
    CourseCandidatesPublishedEvent,
    CourseLikedEvent,
    HandleOutcome,
    OutingFinishedEvent,
    RecomputeJobType,
    RecomputeRequest,
    WeatherBandChangedEvent,
)
from app.application.services.event_intake_service import EventIntakeService
from app.domain.entities import CoupleInput
from app.domain.enums import Season, WeatherBand
from tests.fakes import (
    NOW,
    FakeOutbox,
    FakeProcessed,
    FakeQueue,
    FakeRecommendRepo,
    FakeSentenceRepo,
    FakeUow,
    FixedClock,
    candidate,
)

REGION = "SEOUL-NORTH"


def envelope(event_type: str) -> dict:
    return {"event_id": uuid.uuid4(), "event_type": event_type, "schema_version": 1, "occurred_at": NOW}


def profile(pid: str = "ps_1", profile_version: int = 1, consent_version: int = 1) -> CoupleProfileChangedEvent:
    return CoupleProfileChangedEvent(**envelope("CoupleProfileChanged"), pseudonym_id=pid, consent_status="AGREED",
                                     weaker_fitness_level="LOW", age_band="60s", region_code=REGION,
                                     consent_version=consent_version, profile_version=profile_version)


@pytest.fixture
def parts():
    repo = FakeRecommendRepo()
    repo.replace_candidates(REGION, [candidate("c-1")], 1)
    sentences = FakeSentenceRepo(regions={REGION: ["c-1"]})
    queue, outbox, processed, uow = FakeQueue(), FakeOutbox(), FakeProcessed(), FakeUow()
    service = EventIntakeService(processed, repo, sentences, queue, outbox, uow, FixedClock())
    return service, repo, sentences, queue, outbox, processed, uow


def test_duplicate_event_is_skipped(parts):
    service, _repo, _, queue, *_ = parts
    event = profile()
    assert service.handle_event(event) is HandleOutcome.APPLIED
    jobs = len(queue.jobs)
    assert service.handle_event(event) is HandleOutcome.SKIPPED_DUPLICATE
    assert len(queue.jobs) == jobs


def test_first_profile_saves_input_and_enqueues_region_job_without_versions(parts):
    service, repo, _, queue, _, processed, uow = parts
    event = profile()
    assert service.handle_event(event) is HandleOutcome.APPLIED
    assert repo.couples["ps_1"].weaker_fitness_level == 1
    assert processed.is_processed(event.event_id) and uow.commits == 1
    assert [(job.job_type, job.pseudonym_id, job.region_code) for job in queue.jobs] == [
        (RecomputeJobType.COUPLE_RECOMPUTE, "ps_1", REGION)]
    assert queue.jobs[0].sentence_key is None


def test_stale_profile_and_pre_withdrawal_profile_are_ignored(parts):
    service, repo, _, queue, *_ = parts
    service.handle_event(profile(profile_version=3))
    before = len(queue.jobs)
    assert service.handle_event(profile(profile_version=2)) is HandleOutcome.SKIPPED_STALE
    repo.withdrawn["ps_2"] = 5
    assert service.handle_event(profile("ps_2", profile_version=9, consent_version=5)) is HandleOutcome.SKIPPED_STALE
    assert "ps_2" not in repo.couples and len(queue.jobs) == before


def withdraw(kind: str, pid: str = "ps_1") -> CoupleConsentWithdrawnEvent:
    return CoupleConsentWithdrawnEvent(**envelope("CoupleConsentWithdrawn"), pseudonym_id=pid, withdrawal_type=kind,
                                       consent_version=2)


def test_withdrawal_all_deletes_couple_and_writes_e8_once(parts):
    service, repo, _sentences, _queue, outbox, *_ = parts
    service.handle_event(profile())
    event = withdraw("WITHDRAWAL")
    assert service.handle_event(event) is HandleOutcome.APPLIED
    assert "ps_1" not in repo.couples and repo.withdrawn["ps_1"] == 2
    deleted = outbox.of_type("RecommendationDeleted")
    assert len(deleted) == 1 and deleted[0].payload["pseudonym_id"] == "ps_1"
    assert set(deleted[0].payload) <= {"pseudonym_id", "deleted_at", "cause_event_id"}
    assert service.handle_event(event) is HandleOutcome.SKIPPED_DUPLICATE
    assert len(outbox.of_type("RecommendationDeleted")) == 1


def test_location_withdrawal_only_clears_walks_and_recomputes(parts):
    service, repo, _, queue, outbox, *_ = parts
    service.handle_event(profile())
    service.handle_event(OutingFinishedEvent(**envelope("OutingFinished"), outing_id=uuid.uuid4(),
                                             pseudonym_id="ps_1", course_id=uuid.uuid4(), completed_to_end=True,
                                             rest_count=2))
    history_before = repo.couples["ps_1"].history_version
    jobs_before = len(queue.jobs)
    assert service.handle_event(withdraw("LOCATION_CONSENT_WITHDRAWAL")) is HandleOutcome.APPLIED
    assert repo.walks == {} and "ps_1" in repo.couples
    assert repo.couples["ps_1"].history_version == history_before + 1
    assert outbox.of_type("RecommendationDeleted") == [] and "ps_1" not in repo.withdrawn
    assert len(queue.jobs) == jobs_before + 1


def test_optional_withdrawal_changes_nothing(parts):
    service, repo, _, queue, outbox, processed, _ = parts
    service.handle_event(profile())
    jobs = len(queue.jobs)
    event = withdraw("OPTIONAL_CONSENT_WITHDRAWAL")
    assert service.handle_event(event) is HandleOutcome.APPLIED
    assert "ps_1" in repo.couples and outbox.records == [] and len(queue.jobs) == jobs
    assert processed.is_processed(event.event_id)


def candidates_event(version: int) -> CourseCandidatesPublishedEvent:
    payload = {"course_id": str(uuid.uuid4()), "distance_km": 3.0, "standard_walk_minutes": 80,
               "ascent_level": "LOW", "stair_level": "LOW", "shelter_count": 3,
               "average_shelter_interval_minutes": 20, "max_shelter_interval_minutes": 25,
               "last_checked_date": "2026-11-28", "facility_names": ["솔샘 쉼터"]}
    return CourseCandidatesPublishedEvent(**envelope("CourseCandidatesPublished"), region_code=REGION,
                                          candidate_version=version, candidates=[payload])


def test_candidates_newer_version_replaces_and_enqueues_couples(parts):
    service, repo, _, queue, *_ = parts
    repo.save_couple_input(CoupleInput("ps_1", 1, "60s", REGION, 1, 1))
    assert service.handle_event(candidates_event(2)) is HandleOutcome.APPLIED
    assert repo.candidate_versions[REGION] == 2 and len(repo.candidates[REGION]) == 1
    assert [job.pseudonym_id for job in queue.jobs] == ["ps_1"]
    assert service.handle_event(candidates_event(2)) is HandleOutcome.SKIPPED_STALE


def test_weather_band_enqueues_only_missing_keys_and_drops_older(parts):
    service, _repo, _sentences, queue, *_ = parts
    event = WeatherBandChangedEvent(**envelope("WeatherBandChanged"), region_code=REGION, weather_band=WeatherBand.HOT,
                                    season=Season.SUMMER, base_time=NOW)
    assert service.handle_event(event) is HandleOutcome.APPLIED
    sentence_jobs = [job for job in queue.jobs if job.job_type is RecomputeJobType.SENTENCE_GENERATE]
    assert {job.sentence_key.stage for job in sentence_jobs} == {1, 2, 3}
    older = WeatherBandChangedEvent(**envelope("WeatherBandChanged"), region_code=REGION,
                                    weather_band=WeatherBand.COLD, season=Season.WINTER,
                                    base_time=NOW - timedelta(hours=1))
    count = len(queue.jobs)
    assert service.handle_event(older) is HandleOutcome.SKIPPED_STALE and len(queue.jobs) == count


def test_walk_events_need_couple_input_and_save_once(parts):
    service, repo, _, queue, *_ = parts
    outing = uuid.uuid4()
    liked = CourseLikedEvent(**envelope("CourseLiked"), outing_id=outing, pseudonym_id="ps_9", course_id=uuid.uuid4())
    assert service.handle_event(liked) is HandleOutcome.SKIPPED_NO_INPUT and queue.jobs == []
    service.handle_event(profile("ps_9"))
    again = CourseLikedEvent(**envelope("CourseLiked"), outing_id=outing, pseudonym_id="ps_9", course_id=uuid.uuid4())
    assert service.handle_event(again) is HandleOutcome.APPLIED
    assert repo.couples["ps_9"].history_version == 1 and len(repo.walks) == 1


def test_request_recompute_counts_targets_and_skips_couples_without_input(parts):
    service, repo, _, _queue, *_ = parts
    repo.save_couple_input(CoupleInput("ps_1", 1, "60s", REGION, 1, 1))
    repo.save_couple_input(CoupleInput("ps_2", 2, "50s", REGION, 1, 1))
    accepted = service.request_recompute(RecomputeRequest(target_type="REGION", region=REGION,
                                                          reason="WEIGHT_CHANGED", requested_by="ops-tool"), "req_1")
    assert (accepted.request_id, accepted.target_couple_count, accepted.accepted_job_count) == ("req_1", 2, 2)
    none = service.request_recompute(RecomputeRequest(target_type="COUPLE", pseudonym_id="ps_unknown",
                                                      reason="DATA_FIX", requested_by="ops-tool"), "req_2")
    assert none.accepted_job_count == 0


def test_recompute_request_validates_target_fields():
    with pytest.raises(AiRecommendError) as caught:
        RecomputeRequest(target_type="REGION", reason="DATA_FIX", requested_by="ops-tool")
    assert caught.value.code == "INVALID_RECOMPUTE_TARGET" and caught.value.status_code == 400
