"""The LLM is mocked: FakeClient takes the place of the real client, so the
tests need no torch, no model weights, no API key and no network. Everything
else (reader, prompts, validation, repair, retries, API) is the real code."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for folder in ("api", "evaluation"):
    sys.path.insert(0, str(ROOT / folder))
# Real environment variables win over .env, so a developer's .env cannot
# point the tests at a paid API.
os.environ.update(LLM_PROVIDER="openai", OPENAI_API_KEY="test-key", OPENAI_BASE_URL="http://127.0.0.1:9",
                  LLM_MODEL="fake-model", EXTRACT_PROMPT="extract_v4", LLM_MAX_RETRIES="2",
                  PRICE_INPUT_PER_1M="1", PRICE_OUTPUT_PER_1M="2", BATCH_CONCURRENCY="1")

from fastapi.testclient import TestClient  # noqa: E402

import app as api  # noqa: E402
import llm_client  # noqa: E402


class FakeClient:
    """Gives the queued answers in order (an exception is raised instead) and
    remembers every prompt it was sent."""

    def __init__(self):
        self.answers, self.calls = [], []

    def queue(self, *answers):
        self.answers += answers

    async def ask(self, messages, max_tokens):
        self.calls.append(messages)
        assert self.answers, "the code called the LLM more often than the test expected"
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return llm_client.Reply(a if isinstance(a, str) else json.dumps(a), 100, 20)

    def count_tokens(self, text):
        return len(text) // 4

    async def close(self):
        pass


@pytest.fixture
def llm(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(api, "make_client", lambda settings: fake)

    async def no_wait(seconds):
        pass
    monkeypatch.setattr(llm_client.asyncio, "sleep", no_wait)
    yield fake
    assert not fake.answers, "the code called the LLM less often than the test expected"


@pytest.fixture
def client(llm):
    with TestClient(api.app) as c:
        yield c
