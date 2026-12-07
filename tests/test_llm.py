import pytest

from docspilot.llm import cost_usd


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
