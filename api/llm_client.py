"""One async LLM call with a timeout, for either provider.

ask(messages, max_tokens) -> Reply. Failures become LLMError with the status
code and friendly message the API will return; the provider's own error text is
never passed on (it can contain part of the API key).
"""
import asyncio
import logging
import threading
from dataclasses import dataclass

import httpx

import errors

log = logging.getLogger("analyzer.llm")
MAX_BACKOFF = 8     # seconds to wait before a retry, at most


@dataclass
class Reply:
    text: str
    tokens_in: int
    tokens_out: int


class OpenAIClient:
    """OpenAI-compatible POST {base_url}/chat/completions in JSON mode."""

    def __init__(self, settings):
        self.s = settings
        self.http = httpx.AsyncClient(timeout=settings.timeout_seconds)
        self._enc = None

    async def close(self):
        await self.http.aclose()

    def count_tokens(self, text):
        if self._enc is None:
            try:
                import tiktoken
                self._enc = tiktoken.get_encoding("o200k_base")
            except Exception:       # encoding file not cached and no internet
                log.warning("tiktoken not available: estimating 4 characters per token")
                self._enc = False
        if self._enc:
            return len(self._enc.encode(text, disallowed_special=()))
        return len(text) // 4

    async def ask(self, messages, max_tokens):
        body = {"model": self.s.model, "messages": messages, "temperature": 0,
                "max_completion_tokens": max_tokens,
                "response_format": {"type": "json_object"}}
        if self.s.reasoning_effort:
            body["reasoning_effort"] = self.s.reasoning_effort
        try:
            # httpx's timeout is per read; wait_for limits the whole call, so a
            # server that sends one byte at a time cannot hold a request forever
            async with asyncio.timeout(self.s.timeout_seconds):
                r = await self.http.post(
                    f"{self.s.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.s.api_key.get_secret_value()}"},
                    json=body)
        except (TimeoutError, httpx.TimeoutException):
            raise errors.llm_timeout(self.s.timeout_seconds) from None
        except httpx.HTTPError as exc:
            log.warning("LLM connection failed: %s", type(exc).__name__)
            raise errors.llm_unreachable() from None

        if r.status_code == 429:
            raise errors.llm_rate_limited(_seconds(r.headers.get("retry-after")))
        if r.status_code >= 500:
            raise errors.llm_bad_gateway()
        if r.status_code != 200:                    # 400, 401, 403, 404 ...
            log.error("LLM rejected the request: HTTP %s (check key, model, base URL)",
                      r.status_code)
            raise errors.llm_misconfigured()
        try:
            body = r.json()
            usage = body.get("usage") or {}
            return Reply(body["choices"][0]["message"]["content"] or "",
                         usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            log.warning("LLM response body has an unexpected format")
            raise errors.llm_bad_gateway() from None


class LocalClient:
    """Qwen2.5-0.5B from Days 1-4, one call at a time in a worker thread."""

    def __init__(self, settings):
        self.s = settings
        import local_llm            # loads the model: slow, and needs ~1 GB RAM
        self.llm = local_llm
        self.busy = threading.Lock()

    async def close(self):
        pass

    def count_tokens(self, text):
        return len(self.llm.tok(text, add_special_tokens=False)["input_ids"])

    async def ask(self, messages, max_tokens):
        stop = threading.Event()

        def work():
            with self.busy:
                if stop.is_set():       # timed out while waiting for its turn
                    return None
                return self.llm.ask_json_mode(messages, max_new_tokens=max_tokens,
                                              no_repeat_ngram=12, should_stop=stop.is_set)
        try:
            res = await asyncio.wait_for(asyncio.to_thread(work), self.s.timeout_seconds)
        except TimeoutError:
            # same input, same laptop: a second try would time out again
            raise errors.llm_timeout(self.s.timeout_seconds, retryable=False) from None
        finally:
            stop.set()                  # a thread cannot be killed; this ends its loop
        return Reply(res["answer"], res["tokens_in"], res["tokens_out"])


def _seconds(value):
    """Retry-After as whole seconds, or None (it may also be a date)."""
    try:
        return max(1, int(float(value)))
    except (TypeError, ValueError, OverflowError):
        return None


async def ask_with_retry(client, messages, max_tokens, max_retries):
    """Retry timeouts, rate limits and server errors with growing pauses."""
    for attempt in range(max_retries + 1):
        try:
            return await client.ask(messages, max_tokens)
        except errors.LLMError as err:
            last = attempt == max_retries
            log.warning("LLM call %d/%d failed: %s%s", attempt + 1, max_retries + 1,
                        err.code, "" if err.retryable and not last else " (giving up)")
            if last or not err.retryable:
                raise
            wait = 2 ** attempt
            if err.code == "llm_rate_limited":
                wait = max(wait, err.retry_after if err.retry_after != 60 else 0)
            await asyncio.sleep(min(wait, MAX_BACKOFF))


def make_client(settings):
    return LocalClient(settings) if settings.provider == "local" else OpenAIClient(settings)
