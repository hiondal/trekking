"""RAG 임베딩 어댑터(OpenAI text-embedding-3-small, openai SDK는 이 파일에서만 import)."""
import logging
import time
from collections.abc import Callable
from typing import Any

import openai

logger = logging.getLogger(__name__)

ClientFactory = Callable[..., Any]


class EmbeddingError(Exception):
    """임베딩 호출이 재시도 뒤에도 실패함. 색인은 RAG_INDEX_FAILED, 검색은 RAG_UNAVAILABLE로 바뀜."""


class RagEmbeddings:
    """문서 묶음 · 조회문 임베딩. 본문만 보냄(메타데이터 · 부부 정보 없음).

    일시 실패(시간 초과 · 연결 · 429 · 5xx)는 max_attempts까지 지수 대기 뒤 재시도하고, 그 밖 4xx는 바로 실패.
    call_count는 실제 API 호출 수(시험 · 비용 점검용).
    """

    def __init__(self, api_key: str, model: str, dimension: int, timeout_seconds: float, batch_size: int,
                 max_attempts: int, client_factory: ClientFactory = openai.OpenAI,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.model = model
        self.dimension = dimension
        self._batch_size = batch_size
        self._max_attempts = max(1, max_attempts)
        self._sleep = sleep
        self._client = client_factory(api_key=api_key, timeout=timeout_seconds, max_retries=0)
        self.call_count = 0

    def config_key(self) -> str:
        """입력 지문 · manifest 재료(업체/모델/차원). 바뀌면 벡터 재사용이 꺼짐."""
        return f"openai/{self.model}/{self.dimension}"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """batch_size개씩 묶어 임베딩함. 예외: 재시도 뒤에도 실패면 EmbeddingError."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(self._embed(texts[start:start + self._batch_size]))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """조회문 1개 임베딩. 예외: EmbeddingError."""
        return self._embed([text])[0]

    def _embed(self, batch: list[str]) -> list[list[float]]:
        for attempt in range(1, self._max_attempts + 1):
            try:
                self.call_count += 1
                response = self._client.embeddings.create(model=self.model, input=batch, encoding_format="float")
            except (openai.APITimeoutError, openai.APIConnectionError, openai.RateLimitError,
                    openai.InternalServerError) as error:
                if attempt >= self._max_attempts:
                    raise EmbeddingError(f"임베딩 일시 실패 {attempt}회: {type(error).__name__}") from error
                logger.warning("임베딩 일시 실패 attempt=%d: %s", attempt, type(error).__name__)
                self._sleep(2 ** (attempt - 1))
                continue
            except openai.APIError as error:
                raise EmbeddingError(f"임베딩 요청 거절: {type(error).__name__}") from error
            ordered = sorted(response.data, key=lambda item: item.index)
            vectors = [list(item.embedding) for item in ordered]
            if len(vectors) != len(batch) or any(len(vector) != self.dimension for vector in vectors):
                raise EmbeddingError("임베딩 결과 수 · 차원이 요청과 다름")
            return vectors
        raise EmbeddingError("임베딩 시도 횟수 초과")
