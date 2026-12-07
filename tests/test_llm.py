from dataclasses import FrozenInstanceError

import pytest

from docspilot.llm import LLMResult, complete, cost_usd
from tests.fakes import FakeLLM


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


def test_complete_returns_fake_reply():
    result = complete("hi", client=FakeLLM(reply="hello"))
    assert result.text == "hello"


def test_complete_reports_tokens_and_cost():
    result = complete("hi", client=FakeLLM())
    assert result.input_tokens == 10
    assert result.output_tokens == 5
    assert result.cost_usd == pytest.approx(cost_usd(10, 5))


def test_complete_sends_prompt_to_client():
    fake = FakeLLM()
    complete("hi", client=fake)
    assert fake.last_prompt == "hi"
    assert fake.calls == 1
