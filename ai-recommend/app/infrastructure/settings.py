"""AI 추천 서비스 환경변수 설정 로더.

실제 값은 루트 .env → 서비스 .env 순서(뒤쪽 우선)와 프로세스 환경변수(가장 우선)에서 주입함.
비밀값(키 · 비밀번호)은 기본값 없이 필수로 두고, 업무 상수(가중치 · 한도 · 금칙어)는 설정 표에 둠.
"""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILES = ("../.env", ".env")


class ServerSettings(BaseSettings):
    """API 서버 대기 주소 · 판 정보. /health는 이 값만으로 동작함."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    app_host: str = "0.0.0.0"  # APP_HOST
    app_port: int = 8000  # APP_PORT(로컬 8084, 컨테이너 8000)
    app_version: str = "1.0.0"  # APP_VERSION, /health version
    log_level: str = "INFO"  # LOG_LEVEL


class DatabaseSettings(BaseSettings):
    """MariaDB 접속(런타임 계정)."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    db_host: str  # DB_HOST
    db_port: int = 3306  # DB_PORT
    db_name: str  # DB_NAME(ai_recommend_db)
    db_user: str  # DB_USER(ai_recommend_app)
    db_password: SecretStr  # DB_PASSWORD
    db_pool_size: int = 5  # 프로세스당 연결 수(작업자 동시 처리 수보다 크게)


class MigrationSettings(BaseSettings):
    """Alembic 전용 마이그레이션 계정(DDL). 서비스 실행에는 쓰지 않음."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    db_host: str
    db_port: int = 3306
    db_name: str
    db_migration_user: str  # DB_MIGRATION_USER(ai_recommend_migrator)
    db_migration_password: SecretStr  # DB_MIGRATION_PASSWORD


class Settings(DatabaseSettings):
    """서비스 · 작업자 · 색인 배치 공통 설정. 필수 값이 없으면 조립 때 ValidationError로 알림."""

    app_env: Literal["local", "test", "prod"] = "local"  # APP_ENV
    app_version: str = "1.0.0"  # APP_VERSION
    config_cache_ttl_seconds: int = 60  # CONFIG_CACHE_TTL_SECONDS, 설정 표 프로세스 안 캐시 기한(초)

    # 내부 서비스 토큰(JWT, RS256). 운영 도구 · 정기 작업이 서명, 이 서비스는 공개 키로 확인만 함
    auth_mode: Literal["local_jwt"] = "local_jwt"  # AUTH_MODE(내부 API는 API Gateway를 거치지 않아 늘 JWT 확인)
    service_token_public_key: SecretStr  # SERVICE_TOKEN_PUBLIC_KEY(PEM)
    service_token_issuer: str = "trekking-services"  # SERVICE_TOKEN_ISSUER
    service_token_audience: str = "ai-recommend"  # SERVICE_TOKEN_AUDIENCE

    # 브로커(SNS · SQS) · S3. 로컬은 moto 주소, 운영은 AWS_ENDPOINT_URL을 비움
    aws_region: str = "ap-northeast-2"  # AWS_REGION
    aws_endpoint_url: str | None = None  # AWS_ENDPOINT_URL
    aws_access_key_id: SecretStr | None = None  # AWS_ACCESS_KEY_ID(로컬 가짜 키, 운영은 IRSA)
    aws_secret_access_key: SecretStr | None = None  # AWS_SECRET_ACCESS_KEY
    event_topic_arn: str  # EVENT_TOPIC_ARN
    subscription_queue_url: str  # SUBSCRIPTION_QUEUE_URL(ai-sub, E-1 ~ E-6)
    recompute_queue_url: str  # RECOMPUTE_QUEUE_URL(ai-recompute)
    queue_wait_seconds: int = 10  # 긴 폴링 대기(초, SQS 최대 20)
    queue_batch_size: int = 10  # 한 번에 꺼낼 메시지 수(SQS 최대 10)
    queue_max_deliveries: int = 5  # 이 횟수를 넘겨 받은 메시지는 실패 대기열로(HLA 8.3.1)
    outbox_relay_batch_size: int = 50  # 아웃박스 한 번 중계 건수
    outbox_relay_interval_seconds: float = 1.0  # OUTBOX_RELAY_INTERVAL_SECONDS, 보낼 사건이 없을 때 다음 확인까지 대기

    # LLM(Groq). 제한 시간 · 동시성 · 분당 상한은 계정 계획에 묶인 기술 값이라 환경변수로 둠
    llm_mode: Literal["groq"] = "groq"  # LLM_MODE
    groq_api_key: SecretStr  # GROQ_API_KEY
    groq_model: str = "openai/gpt-oss-20b"  # GROQ_MODEL
    groq_base_url: str | None = None  # GROQ_BASE_URL, 비우면 SDK 기본 주소(https://api.groq.com)
    llm_timeout_seconds: float = 3.0  # NFR-COMM-030a
    llm_max_concurrency: int = 4
    llm_requests_per_minute: int = 600  # Developer 계획 1K RPM의 60%(가정)
    llm_tokens_per_minute: int = 200_000  # 250K TPM의 80%(가정)
    llm_estimated_tokens: int = 3_500  # 1회 지시문 + 출력 상한 추정 토큰
    llm_temperature: float = 0.3
    llm_max_completion_tokens: int = 512
    llm_reasoning_effort: Literal["low", "medium", "high"] = "low"
    breaker_failure_threshold: int = 5  # 연속 실패 수
    breaker_open_seconds: int = 300  # 열림 유지(초)

    # 임베딩(OpenAI)
    embedding_mode: Literal["openai"] = "openai"  # EMBEDDING_MODE
    openai_api_key: SecretStr  # OPENAI_API_KEY
    embedding_model: str = "text-embedding-3-small"  # EMBEDDING_MODEL
    embedding_dimension: int = 1536
    embedding_timeout_seconds: float = 5.0  # 출발값(가정)
    embedding_batch_size: int = 64

    # RAG 색인 · 검색(ai-service-design.md 6장 기본선)
    rag_source_dir: str = "./rag-source"  # RAG_SOURCE_DIR
    rag_index_dir: str = "./rag-index"  # RAG_INDEX_DIR(파드 로컬 복사본)
    rag_index_bucket: str | None = None  # RAG_INDEX_BUCKET, 설정하면 S3 세대 게시 + 로컬 복사(ADR-010)
    rag_index_prefix: str = "rag-index"  # RAG_INDEX_PREFIX, 버킷 안 경로 머리
    rag_top_k: int = 5
    rag_search_mode: Literal["vector", "hybrid"] = "hybrid"
    rag_vector_weight: float = 0.6
    rag_bm25_weight: float = 0.4
    rag_candidate_multiplier: int = 4
    rag_chunk_size: int = 512
    rag_chunk_overlap: int = 128
    rag_keep_generations: int = 3
    rag_embed_max_attempts: int = 3  # 임베딩 일시 실패 때 총 시도 수(색인 배치, 실패면 게시 안 함)


def load_server_settings() -> ServerSettings:
    """서버 대기 주소 설정을 읽음."""
    return ServerSettings()


def load_migration_settings() -> MigrationSettings:
    """마이그레이션 계정 설정을 읽음. 예외: 필수 값이 없으면 pydantic ValidationError."""
    return MigrationSettings()  # type: ignore[call-arg]


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    """서비스 설정을 한 번 읽어 재사용함. 예외: 필수 값이 없으면 pydantic ValidationError."""
    return Settings()  # type: ignore[call-arg]
