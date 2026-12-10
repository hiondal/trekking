"""LLM 호출 재시도 대기 · 비용 계산 · 비용 한도 판정 규칙(NFR-X07, NFR-COMM-030b). 외부 의존 없음."""


def backoff_seconds(attempt: int, base_seconds: float, jitter_ratio: float,
                    retry_after_seconds: float | None) -> float:
    """재시도 대기 시간(초).

    방법: 429 등으로 retry_after가 오면 그 값을 그대로 쓰고, 없으면 base × 2^(attempt-1)에
    흔들림(jitter_ratio 0 ~ 1, 호출 쪽이 넘긴 난수)만큼 더함.
    인자: attempt는 방금 실패한 시도 번호(1부터).
    """
    if retry_after_seconds is not None:
        return max(0.0, retry_after_seconds)
    delay = base_seconds * (2 ** max(0, attempt - 1))
    return delay * (1.0 + max(0.0, min(1.0, jitter_ratio)))


def should_wait(retry_after_seconds: float | None, max_wait_seconds: float) -> bool:
    """retry_after가 최대 대기보다 길면 기다리지 않고 문장 틀로 감(FL-19)."""
    return retry_after_seconds is None or retry_after_seconds <= max_wait_seconds


def estimate_cost_usd(prompt_tokens: int, completion_tokens: int, prompt_price_per_1k: float,
                      completion_price_per_1k: float) -> float:
    """토큰 수와 1천 토큰당 단가(설정값)로 호출 비용(USD)을 셈."""
    return prompt_tokens / 1000 * prompt_price_per_1k + completion_tokens / 1000 * completion_price_per_1k


def cost_ratio(cost_usd: float, monthly_cap_usd: float) -> float:
    """월 누적 비용 ÷ 월 상한. 상한이 0 이하면 이미 한도에 닿은 것으로 봄(1.0)."""
    if monthly_cap_usd <= 0:
        return 1.0
    return cost_usd / monthly_cap_usd


def is_throttled(ratio: float) -> bool:
    """비용 비율이 100% 이상이면 문장 만들기를 멈춤(NFR-X07)."""
    return ratio >= 1.0


def crossed_alert_threshold(previous_ratio: float, new_ratio: float, threshold: float) -> bool:
    """이번 호출로 경보 비율을 처음 넘었는지(previous < threshold <= new) 판정함. 79 · 80 · 81% 경계 시험 대상."""
    return previous_ratio < threshold <= new_ratio
