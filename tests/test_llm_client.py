"""The HTTP client for hosted models, against a fake transport: no network."""
import asyncio
import json
import sys
import threading
import time

import httpx
import pytest

import errors
import llm_client
from config import load_settings

OK = {"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}


def ask(handler):
    async def run():
        c = llm_client.OpenAIClient(load_settings())
        await c.http.aclose()
        c.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            return await c.ask([{"role": "user", "content": "hi"}], 50)
        finally:
            await c.close()
    return asyncio.run(run())


def test_good_answer_and_request():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content), auth=request.headers["authorization"])
        return httpx.Response(200, json=OK)
    assert ask(handler) == llm_client.Reply("{}", 7, 3)
    assert seen["temperature"] == 0
    assert seen["response_format"] == {"type": "json_object"}
    assert seen["auth"] == "Bearer test-key"


@pytest.mark.parametrize("response, code, retryable", [
    (httpx.Response(429, headers={"Retry-After": "5"}), "llm_rate_limited", True),
    (httpx.Response(500), "llm_error", True),
    (httpx.Response(401, text="bad key test-key"), "llm_rejected", False),
    (httpx.Response(200, json={"unexpected": 1}), "llm_error", True)])
def test_error_answers(response, code, retryable):
    with pytest.raises(errors.LLMError) as e:
        ask(lambda request: response)
    assert (e.value.code, e.value.retryable) == (code, retryable)
    assert "test-key" not in e.value.message


@pytest.mark.parametrize("exc, code", [(httpx.ReadTimeout("x"), "llm_timeout"),
                                       (httpx.ConnectError("x"), "llm_unavailable")])
def test_network_problems(exc, code):
    def handler(request):
        raise exc
    with pytest.raises(errors.LLMError) as e:
        ask(handler)
    assert e.value.code == code


def test_retry_after_header():
    assert llm_client._seconds("5") == 5
    assert llm_client._seconds("Wed, 21 Oct 2026 07:28:00 GMT") is None


# ---------------------------------------------- the local model's client
class FakeLocalModel:
    """Stands in for local_llm.py, which would load 1 GB of weights."""
    def __init__(self, answer_after=0):
        self.answer_after, self.stopped = answer_after, threading.Event()

    def tok(self, text, add_special_tokens):
        return {"input_ids": text.split()}

    def ask_json_mode(self, messages, max_new_tokens, no_repeat_ngram, should_stop):
        end = time.monotonic() + self.answer_after
        while time.monotonic() < end:
            if should_stop():
                self.stopped.set()
                return {"answer": "", "tokens_in": 0, "tokens_out": 0}
            time.sleep(0.005)
        return {"answer": "{}", "tokens_in": 7, "tokens_out": 3}


def local_client(monkeypatch, fake, timeout):
    monkeypatch.setitem(sys.modules, "local_llm", fake)
    settings = load_settings().model_copy(update={"provider": "local", "timeout_seconds": timeout})
    return llm_client.make_client(settings)


def test_local_model_answers(monkeypatch):
    c = local_client(monkeypatch, FakeLocalModel(), timeout=5)
    assert c.count_tokens("three short words") == 3
    assert asyncio.run(c.ask([], 50)) == llm_client.Reply("{}", 7, 3)


def test_local_timeout_stops_the_model_and_is_not_retried(monkeypatch):
    fake = FakeLocalModel(answer_after=5)
    c = local_client(monkeypatch, fake, timeout=0.05)
    with pytest.raises(errors.LLMError) as e:
        asyncio.run(llm_client.ask_with_retry(c, [], 50, max_retries=2))
    assert (e.value.code, e.value.retryable) == ("llm_timeout", False)
    assert fake.stopped.wait(2)     # the worker thread really ended
