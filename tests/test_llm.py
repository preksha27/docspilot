from dataclasses import FrozenInstanceError

import pytest

from docspilot.llm import LLMResult, cost_usd


@pytest.mark.parametrize(
    "input_tokens, output_tokens, expected",
    [
        (0, 0, 0.0),
        (1_000_000, 0, 0.25),
        (0, 1_000_000, 1.25),
    ],
)
def test_cost_usd(input_tokens, output_tokens, expected):
    assert cost_usd(input_tokens, output_tokens) == pytest.approx(expected)


def test_LLMResult():
    llmresult = LLMResult(text="hello", input_tokens=10, output_tokens=5, cost_usd=0.001)
    assert llmresult.text == "hello"
    assert llmresult.input_tokens == 10
    assert llmresult.output_tokens == 5
    assert llmresult.cost_usd == pytest.approx(0.001)


def test_LLMresult_is_readonly():
    llmresult = LLMResult(text="hello", input_tokens=10, output_tokens=5, cost_usd=0.001)

    with pytest.raises(FrozenInstanceError):
        llmresult.text = "hi"
