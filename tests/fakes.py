from docspilot.llm import ProviderError


class FakeLLM:
    """Test double for an LLM client: canned reply, no network, no cost.

    fail_times: how many calls fail before it succeeds.
    fail_status: the HTTP status used for those failures (e.g. 429, 400).
    """

    def __init__(self, reply: str = "fake answer", fail_times: int = 0, fail_status: int = 429):
        self.reply = reply
        self.fail_times = fail_times
        self.fail_status = fail_status
        self.calls = 0
        self.last_prompt: str | None = None

    def send(self, prompt: str, system: str | None, model: str, timeout: float) -> dict:
        self.calls += 1
        self.last_prompt = prompt
        if self.calls <= self.fail_times:
            raise ProviderError(self.fail_status, "fake failure")
        return {"text": self.reply, "input_tokens": 10, "output_tokens": 5}
