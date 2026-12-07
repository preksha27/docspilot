import pytest
from tenacity import wait_none


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    """Make retries instant in every test, so the suite stays fast."""
    monkeypatch.setattr("docspilot.llm.RETRY_WAIT", wait_none())
