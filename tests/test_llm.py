import logging
from dataclasses import FrozenInstanceError

import pytest

from docspilot.llm import MAX_ATTEMPTS, LLMResult, ProviderError, complete, cost_usd
from tests.fakes import FakeLLM


# --- Step 1: cost_usd ---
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


# --- Step 2: LLMResult ---
def test_llm_result_holds_fields():
    result = LLMResult(text="hello", input_tokens=10, output_tokens=5, cost_usd=0.001)
    assert result.text == "hello"
    assert result.input_tokens == 10
    assert result.output_tokens == 5
    assert result.cost_usd == pytest.approx(0.001)


def test_llm_result_is_read_only():
    result = LLMResult(text="hello", input_tokens=10, output_tokens=5, cost_usd=0.001)
    with pytest.raises(FrozenInstanceError):
        result.text = "hi"


# --- Step 3: complete() with a fake client ---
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


# --- Step 4: logging ---
def test_complete_logs_tokens_and_cost(caplog):
    caplog.set_level(logging.INFO, logger="docspilot.llm")
    complete("hi", client=FakeLLM())
    assert "input_tokens=10" in caplog.text
    assert "output_tokens=5" in caplog.text
    assert "cost_usd=" in caplog.text


# --- Step 5: retry temporary errors ---
@pytest.mark.parametrize("status", [429, 500, 503])
def test_retries_temporary_errors_then_succeeds(status):
    fake = FakeLLM(reply="ok", fail_times=2, fail_status=status)
    result = complete("hi", client=fake)
    assert result.text == "ok"
    assert fake.calls == 3  # 2 failures + 1 success


def test_gives_up_after_max_attempts():
    fake = FakeLLM(fail_times=100, fail_status=503)
    with pytest.raises(ProviderError):
        complete("hi", client=fake)
    assert fake.calls == MAX_ATTEMPTS


# --- Step 6: never retry client errors ---
@pytest.mark.parametrize("status", [400, 401])
def test_does_not_retry_client_errors(status):
    fake = FakeLLM(fail_times=1, fail_status=status)
    with pytest.raises(ProviderError):
        complete("hi", client=fake)
    assert fake.calls == 1  # failed once, no retry
