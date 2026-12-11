"""통합: 실제 MariaDB 저장소 + moto 대기열 · 주제로 사건 → 순위 → 이유 문장 → 아웃박스 중계 → 철회까지.

LLM · 검색기만 가짜(외부 호출 없음). 월 사용량 행은 시험 전 값으로 되돌림.
"""
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.application.models import (
    CoupleConsentWithdrawnEvent,
    CoupleProfileChangedEvent,
    CourseCandidatesPublishedEvent,
    HandleOutcome,
    OutingFinishedEvent,
    WeatherBandChangedEvent,
)
from app.application.services.event_intake_service import EventIntakeService
from app.application.services.event_relay_service import EventRelayService
from app.application.services.ranking_service import RankingService
from app.application.services.reason_sentence_service import ReasonSentenceService
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.domain.enums import Season, WeatherBand
from app.infrastructure.broker_event_publisher import BrokerEventPublisher
from app.infrastructure.broker_queue_consumer import BrokerQueueConsumer
from app.infrastructure.broker_recompute_queue import BrokerRecomputeQueue, job_from_body
from app.infrastructure.config_store_reader import ConfigStoreReader
from app.infrastructure.mariadb_llm_usage_repository import MariaDbLlmUsageRepository
from app.infrastructure.mariadb_outbox_repository import MariaDbOutboxRepository
from app.infrastructure.mariadb_processed_event_repository import MariaDbProcessedEventRepository
from app.infrastructure.mariadb_recommend_repository import MariaDbRecommendRepository
from app.infrastructure.mariadb_retention_repository import MariaDbRetentionRepository
from app.infrastructure.mariadb_sentence_repository import MariaDbSentenceRepository
from app.infrastructure.rule_score_ranker import RuleScoreRanker
from app.infrastructure.system_clock import SystemClock
from app.presentation.workers.recompute_worker import RecomputeWorker
from tests.fakes import FakeLlm, FakeRetriever, chunk, generation
from tests.integration.conftest import drain

TEXT = "가상 숲길은 쉼터가 3곳 있어 쉬어 가며 천천히 걷기 좋은 길입니다"
QUOTE = "쉼터가 3곳 있어 쉬어 가며 천천히 걷기 좋은"


@pytest.fixture
def usage_guard(infra):
    """가짜 LLM 결과가 남긴 이번 달 사용량을 시험 전 값으로 되돌림."""
    month = datetime.now(UTC).strftime("%Y-%m")
    with infra["engine"].connect() as conn:
        before = conn.execute(text("SELECT * FROM llm_usage_monthly WHERE month = :m"), {"m": month}).mappings().first()
    yield
    with infra["engine"].begin() as conn:
        conn.execute(text("DELETE FROM llm_usage_monthly WHERE month = :m"), {"m": month})
        if before:
            columns = ", ".join(before.keys())
            values = ", ".join(f":{key}" for key in before)
            conn.execute(text(f"INSERT INTO llm_usage_monthly ({columns}) VALUES ({values})"), dict(before))


def envelope(ids, event_type):
    event_id = uuid.uuid4()
    ids["events"].append(str(event_id))
    return {"event_id": event_id, "event_type": event_type, "schema_version": 1, "occurred_at": datetime.now(UTC)}


def services(infra, broker):
    uow, clock = infra["uow"], SystemClock()
    repo, sentences = MariaDbRecommendRepository(uow.connection), MariaDbSentenceRepository(uow.connection)
    queue = BrokerRecomputeQueue(broker["recompute"], infra["factory"])
    outbox, config = MariaDbOutboxRepository(uow.connection), ConfigStoreReader(uow.connection, 0)
    intake = EventIntakeService(MariaDbProcessedEventRepository(uow.connection), repo, sentences, queue, outbox, uow,
                                clock)
    ranking = RankingService(repo, sentences, RuleScoreRanker(), config, queue, outbox, uow, clock)
    return {"uow": uow, "repo": repo, "sentences": sentences, "queue": queue, "outbox": outbox, "config": config,
            "intake": intake, "ranking": ranking, "clock": clock}


def candidates(ids, version):
    rows = [{"course_id": course, "distance_km": 2.5 + n, "standard_walk_minutes": 70 + 20 * n,
             "ascent_level": "LOW", "stair_level": "LOW", "shelter_count": 3,
             "average_shelter_interval_minutes": 15, "max_shelter_interval_minutes": 20,
             "last_checked_date": "2026-11-28", "facility_names": ["가상 쉼터"]}
            for n, course in enumerate(ids["courses"])]
    return CourseCandidatesPublishedEvent(**envelope(ids, "CourseCandidatesPublished"), region_code=ids["region"],
                                          candidate_version=version, candidates=rows)


def profile(ids, pid, profile_version=1, consent_version=1):
    return CoupleProfileChangedEvent(**envelope(ids, "CoupleProfileChanged"), pseudonym_id=pid,
                                     consent_status="AGREED", weaker_fitness_level="LOW", age_band="60s",
                                     region_code=ids["region"], consent_version=consent_version,
                                     profile_version=profile_version)


def test_event_to_ranking_to_sentence_to_relay_and_withdrawal(infra, broker, ids, usage_guard):
    parts = services(infra, broker)
    intake, pid = parts["intake"], ids["pids"][0]
    assert intake.handle_event(candidates(ids, 1)) is HandleOutcome.APPLIED
    weather = WeatherBandChangedEvent(**envelope(ids, "WeatherBandChanged"), region_code=ids["region"],
                                      weather_band=WeatherBand.COLD, season=Season.WINTER,
                                      base_time=datetime.now(UTC))
    assert intake.handle_event(weather) is HandleOutcome.APPLIED
    first = profile(ids, pid)
    assert intake.handle_event(first) is HandleOutcome.APPLIED
    assert intake.handle_event(first) is HandleOutcome.SKIPPED_DUPLICATE

    good = generation("쉼터 3곳이 있어 쉬어 가기 좋아요", "k1", QUOTE)
    llm = FakeLlm([good] * 20)
    sentence = ReasonSentenceService(parts["sentences"], FakeRetriever([chunk("k1", TEXT)]), llm,
                                     MariaDbLlmUsageRepository(parts["uow"].connection), parts["config"],
                                     parts["outbox"], parts["queue"], parts["uow"], parts["clock"],
                                     "openai/text-embedding-3-small/1536")
    worker = RecomputeWorker(parts["ranking"], sentence)
    consumer = BrokerQueueConsumer(broker["recompute"], infra["factory"],
                                   {"job": lambda body: worker.handle(job_from_body(body))}, 5, wait_seconds=1)
    handled = 0
    for _ in range(10):
        count = consumer.poll_once()
        handled += count
        if count == 0:
            break
    assert handled >= 10  # 문장 9건(3코스 × 3단계) + 부부 순위 1건
    reused_before = len(llm.calls)
    assert reused_before == 9  # 같은 조합 키는 한 번만 만들고 다음부터 재사용

    with infra["engine"].connect() as conn:
        ranked = conn.execute(text("SELECT course_id, sentence_type FROM ranked_course WHERE pseudonym_id = :p "
                                   "ORDER BY rank_no"), {"p": pid}).all()
        stored = conn.execute(text("SELECT sentence_type, evidence_chunk_id FROM reason_sentence "
                                   "WHERE course_id = :c AND stage = 1"), {"c": ids["courses"][0]}).one()
    assert [row.course_id for row in ranked] == ids["courses"]
    assert stored.sentence_type == "AI" and stored.evidence_chunk_id == "k1"

    relay = EventRelayService(parts["outbox"], BrokerEventPublisher(broker["topic"], infra["factory"]),
                              parts["config"], parts["uow"])
    assert relay.relay_pending(200) >= 10
    published = drain(broker["sqs"], broker["sink"])
    kinds = {body["event_type"] for body in published}
    assert {"RecommendationComputed", "ReasonSentencePublished"} <= kinds
    computed = next(body for body in published if body.get("pseudonym_id") == pid)
    assert len(computed["rankings"]) == 3 and "sentence" not in computed["rankings"][0]
    assert all(QUOTE not in json.dumps(body, ensure_ascii=False) for body in published)

    withdraw = CoupleConsentWithdrawnEvent(**envelope(ids, "CoupleConsentWithdrawn"), pseudonym_id=pid,
                                           withdrawal_type="WITHDRAWAL", consent_version=2)
    assert intake.handle_event(withdraw) is HandleOutcome.APPLIED
    with infra["engine"].connect() as conn:
        left = sum(conn.execute(text(f"SELECT COUNT(*) FROM {table} WHERE pseudonym_id = :p"),
                                {"p": pid}).scalar()
                   for table in ("couple_input", "recommendation_result", "ranked_course", "walk_record"))
    assert left == 0
    assert intake.handle_event(profile(ids, pid, profile_version=5, consent_version=2)) is HandleOutcome.SKIPPED_STALE
    relay.relay_pending(50)
    deleted = [body for body in drain(broker["sqs"], broker["sink"]) if body["event_type"] == "RecommendationDeleted"]
    assert len(deleted) == 1 and deleted[0]["pseudonym_id"] == pid


def test_location_withdrawal_keeps_couple_and_clears_walks(infra, broker, ids):
    parts = services(infra, broker)
    intake, pid = parts["intake"], ids["pids"][1]
    intake.handle_event(candidates(ids, 1))
    intake.handle_event(profile(ids, pid))
    finished = OutingFinishedEvent(**envelope(ids, "OutingFinished"), outing_id=uuid.uuid4(), pseudonym_id=pid,
                                   course_id=uuid.UUID(ids["courses"][0]), completed_to_end=True, rest_count=1)
    assert intake.handle_event(finished) is HandleOutcome.APPLIED
    withdraw = CoupleConsentWithdrawnEvent(**envelope(ids, "CoupleConsentWithdrawn"), pseudonym_id=pid,
                                           withdrawal_type="LOCATION_CONSENT_WITHDRAWAL", consent_version=1)
    assert intake.handle_event(withdraw) is HandleOutcome.APPLIED
    with infra["engine"].connect() as conn:
        walks = conn.execute(text("SELECT COUNT(*) FROM walk_record WHERE pseudonym_id = :p"), {"p": pid}).scalar()
        couple = conn.execute(text("SELECT COUNT(*) FROM couple_input WHERE pseudonym_id = :p"), {"p": pid}).scalar()
    assert (walks, couple) == (0, 1)
    drain(broker["sqs"], broker["recompute"])


def test_bad_message_goes_to_dead_letter_queue(infra, broker):
    broker["sqs"].send_message(QueueUrl=broker["recompute"], MessageBody="not-json")
    consumer = BrokerQueueConsumer(broker["recompute"], infra["factory"], {"job": lambda body: True}, 5,
                                   wait_seconds=1)
    assert consumer.poll_once() == 1
    dead = broker["sqs"].receive_message(QueueUrl=broker["dlq"], WaitTimeSeconds=1,
                                         MessageAttributeNames=["All"])["Messages"]
    assert dead[0]["Body"] == "not-json"
    assert dead[0]["MessageAttributes"]["failure_reason"]["StringValue"] == "JSON이 아님"


def test_config_store_and_retention_cleanup(infra):
    uow = infra["uow"]
    config = ConfigStoreReader(uow.connection, 0)
    snapshot = config.get_snapshot(["llm.prompt_version", "ranking.weights"])
    assert snapshot.value("llm.prompt_version") == "reason-rag-v2"
    assert snapshot.value("ranking.weights")["shelter_interval"] == 4
    old_id = str(uuid.uuid4())
    with infra["engine"].begin() as conn:
        conn.execute(text("INSERT INTO processed_event (event_id, event_type, processed_at) VALUES (:e, 'CourseLiked', "
                          ":t)"), {"e": old_id, "t": datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)})
    deleted = RetentionCleanupService(MariaDbRetentionRepository(uow.connection), config, SystemClock()).purge()
    assert deleted["processed_event"] >= 1
    with infra["engine"].connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM processed_event WHERE event_id = :e"), {"e": old_id}).scalar() == 0


def test_breaker_state_shared_through_mariadb(infra):
    """작업자 차단기 상태가 llm_breaker_state에 남고 API 지표 쪽 저장소가 같은 값을 읽음."""
    from app.infrastructure.circuit_breaker import CircuitBreaker
    from app.infrastructure.mariadb_breaker_state_repository import MariaDbBreakerStateRepository

    key = f"it-{uuid.uuid4().hex[:8]}"
    repo = MariaDbBreakerStateRepository(infra["uow"].connection)
    breaker = CircuitBreaker(2, 300, state_store=repo, breaker_key=key, reporter="ai-worker:it:1")
    try:
        breaker.record_failure()
        breaker.record_failure()
        shared = repo.load(key)
        assert shared is not None and shared.state == "OPEN" and shared.failure_count == 2
        assert shared.open_until is not None and shared.opened_at is not None and shared.reporter == "ai-worker:it:1"
        breaker.record_success()
        assert repo.load(key).state == "CLOSED"
    finally:
        with infra["engine"].begin() as conn:
            conn.execute(text("DELETE FROM llm_breaker_state WHERE breaker_key = :k"), {"k": key})
