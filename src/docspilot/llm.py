from dataclasses import dataclass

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
