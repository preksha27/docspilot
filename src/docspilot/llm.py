import logging
import os
from dataclasses import dataclass
from typing import Protocol

from tenacity import (
    Retrying,
    before_sleep_log,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

logger = logging.getLogger(__name__)  # "docspilot.llm"

# USD per 1 million tokens (placeholders until step 7)
PRICE_PER_MTOK = {"input": 0.25, "output": 1.25}

# Retry policy
RETRYABLE_STATUSES = {429, 500, 502, 503, 529}  # rate limit + temporary server errors
MAX_ATTEMPTS = 4  # 1 try + 3 retries
RETRY_WAIT = wait_exponential_jitter(
    initial=1, max=20
)  # ~1, 2, 4, 8 s + jitter; tests set this to 0


class ProviderError(Exception):
    """An error from the LLM provider, with its HTTP status code."""

    def __init__(self, status: int, message: str = ""):
        super().__init__(f"provider error {status}: {message}")
        self.status = status


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    total_cost = (
        input_tokens * PRICE_PER_MTOK["input"] + output_tokens * PRICE_PER_MTOK["output"]
    ) / 1_000_000
    return total_cost


@dataclass(frozen=True)
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


class LLMClient(Protocol):
    """Anything with this send() method can be used as an LLM client (fake or real)."""

    def send(self, prompt: str, system: str | None, model: str, timeout: float) -> dict: ...


def _is_retryable(exc: BaseException) -> bool:
    """Retry temporary problems (429, 5xx, timeouts); never retry 4xx like 400/401."""
    if isinstance(exc, TimeoutError):
        return True
    return isinstance(exc, ProviderError) and exc.status in RETRYABLE_STATUSES


def _send_with_retry(client: LLMClient, **kwargs) -> dict:
    retryer = Retrying(
        retry=retry_if_exception(_is_retryable),
        wait=RETRY_WAIT,
        stop=stop_after_attempt(MAX_ATTEMPTS),
        before_sleep=before_sleep_log(logger, logging.WARNING),  # log each retry
        reraise=True,  # after the last attempt, raise the real error
    )
    return retryer(client.send, **kwargs)


def complete(prompt: str, *, client: LLMClient, system: str | None = None) -> LLMResult:
    # Read config on every call, so env changes (and test monkeypatching) take effect
    model = os.getenv("LLM_MODEL", "test-model")
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

    # 1. Call the client, retrying temporary failures
    response = _send_with_retry(client, prompt=prompt, system=system, model=model, timeout=timeout)

    # 2. Work out the cost from the token counts
    input_tokens = response["input_tokens"]
    output_tokens = response["output_tokens"]
    cost = cost_usd(input_tokens, output_tokens)

    # 3. Log every call (never log the prompt text or the API key)
    logger.info(
        "llm_call model=%s input_tokens=%d output_tokens=%d cost_usd=%.6f",
        model,
        input_tokens,
        output_tokens,
        cost,
    )

    # 4. Bundle everything into one result
    return LLMResult(
        text=response["text"],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost,
    )
