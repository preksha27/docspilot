import os
from dataclasses import dataclass
from typing import Protocol

PRICE_PER_MTOK = {"input": 0.25, "output": 1.25}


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
    def send(self, prompt: str, system: str | None, model: str, timeout: float) -> dict: ...


def complete(prompt: str, *, client: LLMClient, system: str | None = None) -> LLMResult:
    model = os.getenv("LLM_MODEL", "test-model")
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

    response = client.send(prompt=prompt, system=system, model=model, timeout=timeout)

    # 2. Work out the cost from the token counts
    input_tokens = response["input_tokens"]
    output_tokens = response["output_tokens"]

    # 3. Bundle everything into one result
    return LLMResult(
        text=response["text"],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd(input_tokens, output_tokens),
    )
