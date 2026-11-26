"""Pick the judge provider from config.

Environment (.env):
  JUDGE_PROVIDER = gemini | openrouter      (default: gemini)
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


def get_judge(provider: str | None = None, model: str | None = None) -> JudgeClient:
    load_dotenv()
    provider = (provider or os.environ.get("JUDGE_PROVIDER") or "gemini").lower()
    if provider not in PROVIDERS:
        raise ValueError(f"unknown JUDGE_PROVIDER {provider!r}; choose from {sorted(PROVIDERS)}")
    cls, key_var, default_model = PROVIDERS[provider]
    key = os.environ.get(key_var)
    if not key:
        raise JudgeError(f"{key_var} is not set (add it to .env)")
    return cls(model or os.environ.get("JUDGE_MODEL") or default_model, key)


__all__ = ["get_judge", "JudgeClient", "JudgeError", "JudgeResponse", "PROVIDERS"]
