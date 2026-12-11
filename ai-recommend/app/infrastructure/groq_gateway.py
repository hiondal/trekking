"""LanguageModelPort 구현(Groq SDK 직접 호출, 구조화 출력 grounded_reason).

허용 목록 대조 · 차단기 · 요청 제한 · 제한 시간을 이 어댑터 한 곳에서 통제함(ai-service-design.md 2.3 · 3.4 · 4.2).
재시도 · 인용 검증 · 사용량 누적은 서비스(ReasonSentenceService) 몫이라 여기서는 1회만 호출함.
"""
import json
import logging
import time
from collections import deque
from collections.abc import Callable
from typing import Any

import groq

from app.application.models import (
    CircuitBreakerMetrics,
    GenerationResult,
    LanguageModelError,
    LlmErrorKind,
    TokenUsage,
)
from app.application.ports import LanguageModelPort
from app.domain.entities import RetrievedChunk, SentenceMaterial
from app.infrastructure import prompts
from app.infrastructure.circuit_breaker import CircuitBreaker
from app.infrastructure.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)

ClientFactory = Callable[..., Any]
_SENT_LOG_SIZE = 50  # 시험 · 점검용으로 남기는 최근 요청 본문 수


def _retry_after_seconds(error: groq.APIStatusError) -> float | None:
    """429 응답 머리 retry-after(초)를 읽음. 없거나 숫자가 아니면 None."""
    raw = error.response.headers.get("retry-after") if error.response is not None else None
    try:
        return float(raw) if raw is not None else None
    except ValueError:
        return None


def _error_detail(error: groq.APIStatusError) -> dict[str, Any]:
    """오류 응답 본문의 error 객체(type · code · failed_generation 유무). 본문이 없거나 모양이 다르면 빈 dict."""
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        inner = body.get("error", body)
        if isinstance(inner, dict):
            return inner
    return {}


class GroqGateway(LanguageModelPort):
    """이유 문장 1개를 Groq에 맡김. 요청 본문 칸은 prompts.ALLOWED_FIELDS 밖이면 보내지 않음(NFR-C08).

    오류 분류: 제한 시간 초과 · 연결 오류 · 5xx · 429 → RETRYABLE, 그 밖 4xx → FAILED,
    JSON 아님 · 문장 2개 이상 → INVALID_OUTPUT. 차단기는 업체 장애(시간 초과 · 연결 · 5xx)만 실패로 셈.
    sent_requests에 최근 보낸 칸 이름 · 메시지를 남겨 허용 목록 자동 대조 시험에 씀.
    """

    def __init__(self, api_key: str, model: str, timeout_seconds: float, temperature: float,
                 max_completion_tokens: int, reasoning_effort: str, estimated_tokens: int,
                 breaker: CircuitBreaker, rate_limiter: RateLimiter, base_url: str | None = None,
                 client_factory: ClientFactory = groq.Groq) -> None:
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._temperature = temperature
        self._max_completion_tokens = max_completion_tokens
        self._reasoning_effort = reasoning_effort
        self._estimated_tokens = estimated_tokens
        self._breaker = breaker
        self._rate_limiter = rate_limiter
        # SDK 자체 재시도는 끔(재시도 횟수 · 대기는 서비스가 설정값으로 통제)
        self._client = client_factory(api_key=api_key, base_url=base_url, timeout=timeout_seconds, max_retries=0)
        self.sent_requests: deque[dict[str, object]] = deque(maxlen=_SENT_LOG_SIZE)

    def model_name(self) -> str:
        """업체/모델 이름(E-9 · 지표 model_used)."""
        return f"groq/{self._model}"

    def circuit_state(self) -> CircuitBreakerMetrics:
        """LLM 호출 없이 차단기 상태만 반환함."""
        return self._breaker.snapshot()

    def generate_reason(self, material: SentenceMaterial, evidence: list[RetrievedChunk], feedback: str,
                        prompt_version: str) -> GenerationResult:
        """지시문 2개로 Groq를 1회 호출하고 구조화 출력을 GenerationResult로 바꿈.

        예외: LanguageModelError(ALLOWLIST_VIOLATION · CIRCUIT_OPEN은 호출 0회, RETRYABLE · FAILED · INVALID_OUTPUT).
        부수효과: 차단기 · 요청 제한 상태 갱신, sent_requests에 보낸 본문 기록.
        """
        payload = material.to_payload()
        field_names = {*payload.keys(), "evidence", *(["feedback"] if feedback else [])}
        self._guard_allowlist(field_names)
        if not self._breaker.allow():
            raise LanguageModelError(LlmErrorKind.CIRCUIT_OPEN, "LLM 차단기 열림", was_called=False)
        try:
            messages = prompts.build_reason_messages(payload, evidence, feedback, prompt_version)
        except KeyError as error:
            logger.error("모르는 지시문 판(설정 표 llm.prompt_version 점검 필요): %s", prompt_version)
            raise LanguageModelError(LlmErrorKind.FAILED, f"모르는 지시문 판: {prompt_version}",
                                     was_called=False) from error
        self.sent_requests.append({"fields": sorted(field_names), "messages": messages})
        started = time.perf_counter()
        try:
            with self._rate_limiter.acquire(self._estimated_tokens):
                response = self._client.chat.completions.create(
                    model=self._model, messages=messages,
                    response_format={"type": "json_schema", "json_schema": {
                        "name": "grounded_reason", "strict": True, "schema": prompts.GROUNDED_SCHEMA}},
                    temperature=self._temperature, max_completion_tokens=self._max_completion_tokens,
                    reasoning_effort=self._reasoning_effort, include_reasoning=False, stream=False,
                    timeout=self._timeout_seconds)
        except (groq.APITimeoutError, groq.APIConnectionError) as error:
            self._breaker.record_failure()
            raise LanguageModelError(LlmErrorKind.RETRYABLE, f"LLM 연결 실패: {type(error).__name__}",
                                     latency_ms=self._elapsed(started)) from error
        except groq.APIStatusError as error:
            raise self._status_error(error, started) from error
        self._breaker.record_success()
        latency_ms = self._elapsed(started)
        usage = self._token_usage(response)
        content = response.choices[0].message.content if response.choices else None
        return self._parse_grounded(content, str(getattr(response, "model", "") or self._model), prompt_version,
                                    latency_ms, usage)

    def _status_error(self, error: groq.APIStatusError, started: float) -> LanguageModelError:
        """HTTP 상태 오류를 종류별 LanguageModelError로 바꿈. 5xx만 차단기 실패로 셈."""
        latency_ms = self._elapsed(started)
        status = error.status_code
        if status >= 500:
            self._breaker.record_failure()
            return LanguageModelError(LlmErrorKind.RETRYABLE, f"LLM 업체 오류 {status}", latency_ms=latency_ms)
        self._breaker.record_success()  # 업체가 응답함(장애 아님). 반열림 시험 호출 자리를 풀어 줌
        if status == 429:
            return LanguageModelError(LlmErrorKind.RETRYABLE, "LLM 분당 한도 초과(429)",
                                      retry_after_seconds=_retry_after_seconds(error), latency_ms=latency_ms)
        detail = _error_detail(error)
        if status == 400 and (detail.get("code") == "json_validate_failed" or detail.get("failed_generation")):
            # 업체가 모델 출력을 스키마로 만들지 못함 = 형식 오류(3.4 INVALID_OUTPUT → 재작성). 실패 출력 본문은 남기지 않음
            logger.warning("LLM 출력 형식 오류(400) code=%s", detail.get("code"))
            return LanguageModelError(LlmErrorKind.INVALID_OUTPUT, "LLM 출력이 지정 형식이 아님(400)",
                                      latency_ms=latency_ms)
        logger.error("LLM 요청 거절 status=%s type=%s code=%s(지시문 · 스키마 점검 필요)", status, detail.get("type"),
                     detail.get("code"))
        return LanguageModelError(LlmErrorKind.FAILED, f"LLM 요청 거절 {status}", latency_ms=latency_ms)

    @staticmethod
    def _guard_allowlist(field_names: set[str]) -> None:
        """요청 본문 칸이 허용 목록 안인지 대조함. 밖의 칸이 있으면 보내지 않고 경보 로그를 남김."""
        outside = sorted(field_names - prompts.ALLOWED_FIELDS)
        if outside:
            logger.error("LLM 허용 목록 위반 칸 차단: %s", ", ".join(outside))
            raise LanguageModelError(LlmErrorKind.ALLOWLIST_VIOLATION, f"허용 목록 밖 칸: {', '.join(outside)}",
                                     was_called=False)

    @staticmethod
    def _elapsed(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)

    @staticmethod
    def _token_usage(response: Any) -> TokenUsage:
        """응답 usage를 TokenUsage로 바꿈. 없으면 0."""
        usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        total = int(getattr(usage, "total_tokens", 0) or prompt_tokens + completion_tokens)
        return TokenUsage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=total)

    @staticmethod
    def _parse_grounded(content: str | None, model: str, prompt_version: str, latency_ms: int,
                        usage: TokenUsage) -> GenerationResult:
        """구조화 출력 본문을 검사해 GenerationResult로 바꿈.

        예외: JSON 아님 · 필수 칸 없음 · 문장 2개 이상 → LanguageModelError(INVALID_OUTPUT, 호출은 일어남).
        """
        def invalid(reason: str) -> LanguageModelError:
            return LanguageModelError(LlmErrorKind.INVALID_OUTPUT, reason, latency_ms=latency_ms, token_usage=usage)

        try:
            body = json.loads(content or "")
        except json.JSONDecodeError as error:
            raise invalid("응답이 JSON이 아님") from error
        if not isinstance(body, dict) or not isinstance(body.get("sentences"), list):
            raise invalid("sentences 칸이 없음")
        sentences = body["sentences"]
        missing = str(body.get("missing") or "")
        if len(sentences) > 1:
            raise invalid("문장이 2개 이상임")
        model_used = model if model.startswith("groq/") else f"groq/{model}"
        if not sentences:
            return GenerationResult(sentence=None, chunk_id=None, quote=None, missing=missing, model_used=model_used,
                                    prompt_version=prompt_version, latency_ms=latency_ms, token_usage=usage)
        first = sentences[0]
        if not isinstance(first, dict) or not all(isinstance(first.get(name), str) for name in
                                                  ("text", "chunk_id", "quote")):
            raise invalid("문장 칸(text · chunk_id · quote) 형식이 맞지 않음")
        return GenerationResult(sentence=first["text"], chunk_id=first["chunk_id"], quote=first["quote"],
                                missing=missing, model_used=model_used, prompt_version=prompt_version,
                                latency_ms=latency_ms, token_usage=usage)
