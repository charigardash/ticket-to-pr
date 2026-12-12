import logging
import random
import time
from typing import Protocol

import httpx

log = logging.getLogger(__name__)


class LlmError(Exception):
    pass


class LlmClient(Protocol):
    """Provider-agnostic. Business logic depends on this, never on Gemini directly."""

    def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class GeminiClient:
    """Gemini via its OpenAI-compatible endpoint, with timeouts and retries (exponential backoff + jitter)."""

    def __init__(self, api_key: str, model: str, base_url: str,
                 timeout_s: int = 60, max_attempts: int = 3):
        self.model = model
        self.max_attempts = max_attempts
        self.http = httpx.Client(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_s, connect=5),
            headers={"Authorization": f"Bearer {api_key}"},
        )

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        body = {
            "model": self.model,
            "temperature": 0.2,                             # low = more deterministic code
            "response_format": {"type": "json_object"},     # ask for JSON
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        last: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                r = self.http.post("/chat/completions", json=body)
                if r.status_code == 429 or r.status_code >= 500:
                    last = LlmError(f"LLM returned HTTP {r.status_code}")  # transient: retry
                elif r.status_code >= 400:
                    raise LlmError(f"LLM request rejected: HTTP {r.status_code}")  # our bug: don't retry
                else:
                    try:
                        text = r.json()["choices"][0]["message"]["content"] or ""
                    except (KeyError, IndexError, ValueError) as exc:
                        raise LlmError("Unexpected LLM response shape") from exc
                    if not text.strip():
                        raise LlmError("Model returned empty content")
                    return text
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last = exc  # timeout or network error: retry
            if attempt < self.max_attempts:
                delay = (2 ** (attempt - 1)) + random.random()  # 1s, 2s, 4s plus jitter
                log.warning("LLM call failed (attempt %d/%d): %s. Retrying in %.1fs",
                            attempt, self.max_attempts, last, delay)
                time.sleep(delay)
        raise LlmError(f"LLM unavailable after {self.max_attempts} attempts") from last
