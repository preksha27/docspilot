PRICE_PER_MTOK = {"input": 0.25, "output": 1.25}


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    total_cost = (
        input_tokens * PRICE_PER_MTOK["input"] + output_tokens * PRICE_PER_MTOK["output"]
    ) / 1_000_000
    return total_cost
