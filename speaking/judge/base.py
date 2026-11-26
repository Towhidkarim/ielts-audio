"""Provider-neutral interface for the LLM judge.

Grading logic (prompts, schema, median-of-N) is built on top of `JudgeClient.complete_json`
and never talks to a provider directly, so providers can be swapped by config.
"""
from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class JudgeError(RuntimeError):
    """Raised when a provider call fails or never returns valid JSON."""


@dataclass
class JudgeResponse:
    data: dict
    model: str
    provider: str
    latency_s: float
    usage: dict = field(default_factory=dict)
    raw_text: str = ""


class JudgeClient(ABC):
    provider: str = "base"

    def __init__(self, model: str, api_key: str, timeout_s: float = 120.0, max_retries: int = 2):
        self.model = model
        self._api_key = api_key
        self.timeout_s = timeout_s
        self.max_retries = max_retries

    @abstractmethod
    def _call(self, system: str, user: str, schema: dict, max_tokens: int) -> tuple[str, dict]:
        """Send one request. Return (response_text, usage_dict). Raise JudgeError on HTTP failure."""

    def complete_json(self, system: str, user: str, schema: dict, max_tokens: int = 4000) -> JudgeResponse:
        """Ask for a JSON object matching `schema`. Retries on invalid JSON or transient errors."""
        last_err: Exception | None = None
        attempts = 0
        for attempt in range(self.max_retries + 1):
            attempts += 1
            t = time.time()
            try:
                text, usage = self._call(system, user, schema, max_tokens)
                data = json.loads(_strip_fences(text))
                if not isinstance(data, dict):
                    raise JudgeError(f"expected a JSON object, got {type(data).__name__}")
                return JudgeResponse(data, self.model, self.provider, round(time.time() - t, 2), usage, text)
            except (json.JSONDecodeError, JudgeError) as e:
                last_err = e
                if isinstance(e, JudgeError) and getattr(e, "fatal", False):
                    break
                time.sleep(1.5 * (attempt + 1))
        raise JudgeError(f"{self.provider}/{self.model} failed after {attempts} attempt(s): {last_err}")


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return t.strip()


def fatal(msg: str) -> JudgeError:
    """An error that retrying will not fix (bad key, unknown model)."""
    e = JudgeError(msg)
    e.fatal = True  # type: ignore[attr-defined]
    return e
