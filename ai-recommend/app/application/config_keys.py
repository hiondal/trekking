"""설정 표(service_config) 키 이름 모음. 값은 마이그레이션 시드 · 운영 중 변경으로만 정함(코드에 값 없음)."""

RANKING_WEIGHTS = "ranking.weights"  # 순위 가중치 · 단계별 한도 · 경사 점수(평평한 dict)
RANKING_WEIGHT_VERSION = "ranking.weight_version"  # 가중치 판(E-7 weight_version)
COMPARISON_GROUP_RATIO = "ranking.comparison_group_ratio"  # 비교 묶음 비율 0 ~ 1

FORBIDDEN_WORDS = "sentence.forbidden_words"  # 금칙어(사람 가리키기 · 건강 약속 · 진단 · 처방)
GENERIC_FACILITY_WORDS = "sentence.generic_facility_words"  # 일반 시설어
PROMPT_VERSION = "llm.prompt_version"  # 쓸 지시문 묶음 판
MONTHLY_CAP_USD = "llm.monthly_cap_usd"  # 월 비용 상한(USD)
ALERT_THRESHOLD_RATIO = "llm.alert_threshold_ratio"  # 비용 경보 비율
MAX_ATTEMPTS = "llm.max_attempts"  # 일시 실패 때 총 시도 수(첫 시도 포함)
RETRY_BASE_SECONDS = "llm.retry_base_seconds"  # 지수 대기 기준(초)
MAX_RETRY_WAIT_SECONDS = "llm.max_retry_wait_seconds"  # 429 retry-after 최대 대기(초)
PROMPT_PRICE_PER_1K = "llm.prompt_price_per_1k"  # 입력 1천 토큰 단가(USD)
COMPLETION_PRICE_PER_1K = "llm.completion_price_per_1k"  # 출력 1천 토큰 단가(USD)
MAX_CITATION_REWRITES = "llm.max_citation_rewrites"  # 인용 재작성 상한
MAX_LLM_CALLS_PER_KEY = "llm.max_llm_calls_per_key"  # 조합 키당 LLM 호출 상한

OUTBOX_MAX_ATTEMPTS = "outbox.max_attempts"  # 아웃박스 발행 최대 시도(넘으면 FAILED + 경보)

RETENTION_CONSENT_WITHDRAWAL_DAYS = "retention.consent_withdrawal_days"
RETENTION_LLM_USAGE_MONTHS = "retention.llm_usage_months"
RETENTION_OUTBOX_SENT_DAYS = "retention.outbox_sent_days"
RETENTION_OUTBOX_FAILED_DAYS = "retention.outbox_failed_days"
RETENTION_PROCESSED_EVENT_DAYS = "retention.processed_event_days"

SENTENCE_KEYS = [FORBIDDEN_WORDS, GENERIC_FACILITY_WORDS, PROMPT_VERSION, MONTHLY_CAP_USD, ALERT_THRESHOLD_RATIO,
                 MAX_ATTEMPTS, RETRY_BASE_SECONDS, MAX_RETRY_WAIT_SECONDS, PROMPT_PRICE_PER_1K,
                 COMPLETION_PRICE_PER_1K, MAX_CITATION_REWRITES, MAX_LLM_CALLS_PER_KEY]
RANKING_KEYS = [RANKING_WEIGHTS, RANKING_WEIGHT_VERSION, COMPARISON_GROUP_RATIO]
RETENTION_KEYS = [RETENTION_CONSENT_WITHDRAWAL_DAYS, RETENTION_LLM_USAGE_MONTHS, RETENTION_OUTBOX_SENT_DAYS,
                  RETENTION_OUTBOX_FAILED_DAYS, RETENTION_PROCESSED_EVENT_DAYS]
