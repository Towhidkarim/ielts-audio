"""Pick the judge provider from config.

Environment (.env):
  JUDGE_PROVIDER = openrouter | gemini      (default: openrouter)
  JUDGE_MODEL    = provider-specific model id (default per provider below)
  GEMINI_API_KEY / OPENROUTER_API_KEY
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

from .base import JudgeClient, JudgeError, JudgeResponse
from .gemini import GeminiJudge
from .openrouter import OpenRouterJudge

PROVIDERS = {
    "gemini": (GeminiJudge, "GEMINI_API_KEY", "gemini-4-hydrogen"),
    "openrouter": (OpenRouterJudge, "OPENROUTER_API_KEY", "anthropic/claude-haiku-5.5"),
}


FALLBACK_DEFAULTS = {"gemini": "gemini-3.8-flash", "openrouter": "anthropic/claude-sonnet-5.5"}


class FallbackJudge(JudgeClient):
    """Try the primary model; on a non-fatal failure (overload, timeout, bad JSON) use the fallback."""

    def __init__(self, primary: JudgeClient, fallback: JudgeClient):
        self.primary, self.fallback = primary, fallback
        self.provider, self.model = primary.provider, primary.model

    def _call(self, system, user, schema, max_tokens):  # pragma: no cover - not used
        raise NotImplementedError

    def complete_json(self, system: str, user: str, schema: dict, max_tokens: int = 4000) -> JudgeResponse:
        try:
            return self.primary.complete_json(system, user, schema, max_tokens)
        except JudgeError as e:
            if getattr(e, "fatal", False):
                raise
            r = self.fallback.complete_json(system, user, schema, max_tokens)
            r.usage = {**r.usage, "fallback_from": self.primary.model, "primary_error": str(e)[:200]}
            return r


def get_judge(provider: str | None = None, model: str | None = None, with_fallback: bool = True) -> JudgeClient:
    """JUDGE_FALLBACK_MODEL (default per provider; "none" disables) is used when the primary fails."""
    load_dotenv()
    provider = (provider or os.environ.get("JUDGE_PROVIDER") or "openrouter").lower()
    if provider not in PROVIDERS:
        raise ValueError(f"unknown JUDGE_PROVIDER {provider!r}; choose from {sorted(PROVIDERS)}")
    cls, key_var, default_model = PROVIDERS[provider]
    key = os.environ.get(key_var)
    if not key:
        raise JudgeError(f"{key_var} is not set (add it to .env)")
    timeout = float(os.environ.get("JUDGE_TIMEOUT_S", "150"))
    primary = cls(model or os.environ.get("JUDGE_MODEL") or default_model, key, timeout_s=timeout, max_retries=1)
    fb_model = os.environ.get("JUDGE_FALLBACK_MODEL", FALLBACK_DEFAULTS.get(provider, ""))
    if with_fallback and fb_model and fb_model.lower() != "none" and fb_model != primary.model:
        return FallbackJudge(primary, cls(fb_model, key, timeout_s=timeout, max_retries=1))
    return primary


__all__ = ["get_judge", "FallbackJudge", "JudgeClient", "JudgeError", "JudgeResponse", "PROVIDERS"]
