class FakeLLM:
    """Test double for an LLM client: canned reply, no network, no cost."""

    def __init__(self, reply: str = "fake answer"):
        self.reply = reply
        self.calls = 0
        self.last_prompt: str | None = None

    def send(self, prompt: str, system: str | None, model: str, timeout: float) -> dict:
        self.calls += 1
        self.last_prompt = prompt
        return {"text": self.reply, "input_tokens": 10, "output_tokens": 5}
