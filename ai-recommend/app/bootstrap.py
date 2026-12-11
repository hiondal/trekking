"""구현체 생성 · 주입을 담당하는 유일한 조립 지점(API · 작업자 · 예약 작업 · 색인 배치 · 평가)."""
import os
import socket
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.application.ports import ServiceTokenVerifierPort
from app.application.services.event_intake_service import EventIntakeService
from app.application.services.event_relay_service import EventRelayService
from app.application.services.ops_status_service import OpsStatusService
from app.application.services.rag_eval_service import RagEvalService
from app.application.services.rag_index_service import RagIndexService
from app.application.services.ranking_service import RankingService
from app.application.services.reason_sentence_service import ReasonSentenceService
from app.application.services.retention_cleanup_service import RetentionCleanupService
from app.infrastructure.broker_clients import build_client_factory
from app.infrastructure.broker_event_publisher import BrokerEventPublisher
from app.infrastructure.broker_queue_consumer import BrokerQueueConsumer
from app.infrastructure.broker_recompute_queue import BrokerRecomputeQueue, job_from_body
from app.infrastructure.circuit_breaker import CircuitBreaker
from app.infrastructure.config_store_reader import ConfigStoreReader
from app.infrastructure.groq_gateway import GroqGateway
from app.infrastructure.jwt_service_token_verifier import JwtServiceTokenVerifier
from app.infrastructure.mariadb_breaker_state_repository import MariaDbBreakerStateRepository
from app.infrastructure.mariadb_llm_usage_repository import MariaDbLlmUsageRepository
from app.infrastructure.mariadb_outbox_repository import MariaDbOutboxRepository
from app.infrastructure.mariadb_processed_event_repository import MariaDbProcessedEventRepository
from app.infrastructure.mariadb_recommend_repository import MariaDbRecommendRepository
from app.infrastructure.mariadb_retention_repository import MariaDbRetentionRepository
from app.infrastructure.mariadb_sentence_repository import MariaDbSentenceRepository
from app.infrastructure.mariadb_unit_of_work import MariaDbUnitOfWork, build_engine
from app.infrastructure.rag_embeddings import RagEmbeddings
from app.infrastructure.rag_indexer import RagIndexer
from app.infrastructure.rag_retriever import RagRetriever
from app.infrastructure.rag_store import RagStore
from app.infrastructure.rate_limiter import RateLimiter
from app.infrastructure.rule_score_ranker import RuleScoreRanker
from app.infrastructure.settings import Settings, load_settings
from app.infrastructure.system_clock import SystemClock
from app.presentation.workers.event_consumer import EventConsumer
from app.presentation.workers.nightly_job import NightlyJob
from app.presentation.workers.outbox_relay_worker import OutboxRelayWorker
from app.presentation.workers.recompute_worker import RecomputeWorker


@dataclass(frozen=True)
class ApiServices:
    """API 프로세스가 쓰는 서비스 묶음(라우터는 이 세 칸만 씀)."""

    intake: EventIntakeService
    ops: OpsStatusService
    token_verifier: ServiceTokenVerifierPort


@dataclass(frozen=True)
class _Core:
    """DB · 브로커 · 설정 · 저장소 공통 부품(프로세스당 1벌)."""

    settings: Settings
    uow: MariaDbUnitOfWork
    client_factory: Any
    clock: SystemClock
    config: ConfigStoreReader
    queue: BrokerRecomputeQueue
    outbox: MariaDbOutboxRepository
    processed: MariaDbProcessedEventRepository
    recommend_repo: MariaDbRecommendRepository
    sentence_repo: MariaDbSentenceRepository
    usage: MariaDbLlmUsageRepository


@lru_cache(maxsize=1)
def _core() -> _Core:
    settings = load_settings()
    engine = build_engine(settings.db_host, settings.db_port, settings.db_name, settings.db_user,
                          settings.db_password.get_secret_value(), settings.db_pool_size)
    uow = MariaDbUnitOfWork(engine)
    client_factory = build_client_factory(settings)
    return _Core(
        settings=settings, uow=uow, client_factory=client_factory, clock=SystemClock(),
        config=ConfigStoreReader(uow.connection, settings.config_cache_ttl_seconds),
        queue=BrokerRecomputeQueue(settings.recompute_queue_url, client_factory),
        outbox=MariaDbOutboxRepository(uow.connection), processed=MariaDbProcessedEventRepository(uow.connection),
        recommend_repo=MariaDbRecommendRepository(uow.connection),
        sentence_repo=MariaDbSentenceRepository(uow.connection), usage=MariaDbLlmUsageRepository(uow.connection))


BREAKER_KEY = "groq"  # 공유 행 키(2단계 Redis 키 ai:breaker:groq와 같은 이름)


def _language_model(settings: Settings, breaker_store: MariaDbBreakerStateRepository | None = None,
                    reporter: str = "") -> GroqGateway:
    """LLM 게이트웨이(차단 판단 · 요청 제한은 프로세스 안 상태). breaker_store를 주면 차단기 상태를 공유 행에 남김."""
    return GroqGateway(
        api_key=settings.groq_api_key.get_secret_value(), model=settings.groq_model,
        timeout_seconds=settings.llm_timeout_seconds, temperature=settings.llm_temperature,
        max_completion_tokens=settings.llm_max_completion_tokens, reasoning_effort=settings.llm_reasoning_effort,
        estimated_tokens=settings.llm_estimated_tokens,
        breaker=CircuitBreaker(settings.breaker_failure_threshold, settings.breaker_open_seconds,
                               state_store=breaker_store, breaker_key=BREAKER_KEY, reporter=reporter),
        rate_limiter=RateLimiter(settings.llm_max_concurrency, settings.llm_requests_per_minute,
                                 settings.llm_tokens_per_minute),
        base_url=settings.groq_base_url)


def _rag_parts(settings: Settings, client_factory: Any = None) -> tuple[RagStore, RagEmbeddings]:
    """세대 저장소 · 임베딩 어댑터. 버킷이 있으면 S3 세대 게시 + 로컬 복사."""
    store = RagStore(settings.rag_index_dir, settings.rag_keep_generations, bucket=settings.rag_index_bucket,
                     prefix=settings.rag_index_prefix,
                     client_factory=client_factory if settings.rag_index_bucket else None)
    embeddings = RagEmbeddings(
        api_key=settings.openai_api_key.get_secret_value(), model=settings.embedding_model,
        dimension=settings.embedding_dimension, timeout_seconds=settings.embedding_timeout_seconds,
        batch_size=settings.embedding_batch_size, max_attempts=settings.rag_embed_max_attempts)
    return store, embeddings


def _retriever(settings: Settings, store: RagStore, embeddings: RagEmbeddings, mode: str | None = None) -> RagRetriever:
    return RagRetriever(store, embeddings, settings.rag_top_k, settings.rag_candidate_multiplier,
                        settings.rag_vector_weight, settings.rag_bm25_weight, mode or settings.rag_search_mode)


def _intake(core: _Core) -> EventIntakeService:
    return EventIntakeService(core.processed, core.recommend_repo, core.sentence_repo, core.queue, core.outbox,
                              core.uow, core.clock)


def create_service() -> ApiServices:
    """API 서비스 묶음. 예외: 필수 설정이 없으면 pydantic ValidationError."""
    core = _core()
    settings = core.settings
    ops = OpsStatusService(core.recommend_repo, core.sentence_repo, core.queue, core.usage,
                           _language_model(settings), core.config, core.clock,
                           breaker_state=MariaDbBreakerStateRepository(core.uow.connection), breaker_key=BREAKER_KEY)
    verifier = JwtServiceTokenVerifier(settings.service_token_issuer, settings.service_token_audience,
                                       settings.service_token_public_key.get_secret_value())
    return ApiServices(intake=_intake(core), ops=ops, token_verifier=verifier)


def create_reason_sentence_service() -> ReasonSentenceService:
    """이유 문장 서비스(작업자 · 밤 작업)."""
    core = _core()
    store, embeddings = _rag_parts(core.settings, core.client_factory)
    llm = _language_model(core.settings, MariaDbBreakerStateRepository(core.uow.connection),
                          reporter=f"ai-worker:{socket.gethostname()}:{os.getpid()}")
    return ReasonSentenceService(
        core.sentence_repo, _retriever(core.settings, store, embeddings), llm,
        core.usage, core.config, core.outbox, core.queue, core.uow, core.clock, embeddings.config_key())


def create_event_consumer() -> BrokerQueueConsumer:
    """구독 대기열(E-1 ~ E-6) 작업자."""
    core = _core()
    consumer = EventConsumer(_intake(core))
    return BrokerQueueConsumer(core.settings.subscription_queue_url, core.client_factory, {"event": consumer.handle},
                               core.settings.queue_max_deliveries, core.settings.queue_wait_seconds,
                               core.settings.queue_batch_size)


def create_recompute_worker() -> BrokerQueueConsumer:
    """재계산 대기열(부부 순위 · 이유 문장) 작업자."""
    core = _core()
    ranking = RankingService(core.recommend_repo, core.sentence_repo, RuleScoreRanker(), core.config, core.queue,
                             core.outbox, core.uow, core.clock)
    worker = RecomputeWorker(ranking, create_reason_sentence_service())
    return BrokerQueueConsumer(core.settings.recompute_queue_url, core.client_factory,
                               {"job": lambda body: worker.handle(job_from_body(body))},
                               core.settings.queue_max_deliveries, core.settings.queue_wait_seconds,
                               core.settings.queue_batch_size)


def create_outbox_relay_worker() -> OutboxRelayWorker:
    """아웃박스 중계 작업자."""
    core = _core()
    relay = EventRelayService(core.outbox, BrokerEventPublisher(core.settings.event_topic_arn, core.client_factory),
                              core.config, core.uow)
    return OutboxRelayWorker(relay, core.settings.outbox_relay_batch_size, core.settings.outbox_relay_interval_seconds)


def create_nightly_job() -> NightlyJob:
    """밤 작업(문장 재시도 적재 · 보관 기간 정리)."""
    core = _core()
    retention = RetentionCleanupService(MariaDbRetentionRepository(core.uow.connection), core.config, core.clock)
    return NightlyJob(create_reason_sentence_service(), retention)


def create_rag_index_service() -> RagIndexService:
    """색인 배치(게시 뒤 바뀐 코스 조합 키를 문장 작업으로 넣음)."""
    core = _core()
    store, embeddings = _rag_parts(core.settings, core.client_factory)
    indexer = RagIndexer(core.settings.rag_source_dir, store, embeddings, core.settings.rag_chunk_size,
                         core.settings.rag_chunk_overlap)
    return RagIndexService(indexer, core.sentence_repo, core.queue, core.clock)


def create_rag_eval_service(mode: str) -> RagEvalService:
    """평가(A10). DB · 브로커 없이 색인 세대 · 임베딩만 씀. 범위 표는 활성 세대 scope_map.json."""
    settings = load_settings()
    store, embeddings = _rag_parts(settings, build_client_factory(settings) if settings.rag_index_bucket else None)
    active = store.sync_active()
    scope_map: dict[str, list[str]] = store.read_json(Path(active), "scope_map.json") if active else {}
    return RagEvalService(_retriever(settings, store, embeddings, mode), mode, scope_map)
