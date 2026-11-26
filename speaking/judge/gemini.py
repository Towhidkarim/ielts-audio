"""Gemini API (Google AI Studio key) adapter, via REST."""
from __future__ import annotations

import os

import requests

from .base import JudgeClient, JudgeError, fatal

API = "https://generativelanguage.googleapis.com/v1beta"


class GeminiJudge(JudgeClient):
    provider = "gemini"

    def _call(self, system: str, user: str, schema: dict, max_tokens: int) -> tuple[str, dict]:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "maxOutputTokens": max_tokens,
            },
        }
        # JUDGE_THINKING: low | medium | high (Gemini 3+ thinkingLevel); empty = model default
        level = os.environ.get("JUDGE_THINKING", "low").strip().lower()
        if level and level != "default":
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": level}
        try:
            r = requests.post(f"{API}/models/{self.model}:generateContent",
                              headers={"x-goog-api-key": self._api_key}, json=body, timeout=self.timeout_s)
        except requests.RequestException as e:
            raise JudgeError(f"network error: {type(e).__name__}: {e}") from e
        if r.status_code in (400, 401, 403, 404):
            raise fatal(f"HTTP {r.status_code}: {r.text[:300]}")
        if not r.ok:
            raise JudgeError(f"HTTP {r.status_code}: {r.text[:300]}")
        out = r.json()
        cands = out.get("candidates") or []
        if not cands:
            raise JudgeError(f"no candidates (promptFeedback={out.get('promptFeedback')})")
        parts = cands[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text:
            raise JudgeError(f"empty response (finishReason={cands[0].get('finishReason')})")
        return text, out.get("usageMetadata", {})


def list_models(api_key: str) -> list[str]:
    """Model ids this key can call with generateContent."""
    names, token = [], None
    while True:
        params = {"pageSize": 1000, **({"pageToken": token} if token else {})}
        r = requests.get(f"{API}/models", headers={"x-goog-api-key": api_key}, params=params, timeout=60)
        r.raise_for_status()
        d = r.json()
        names += [m["name"].removeprefix("models/") for m in d.get("models", [])
                  if "generateContent" in m.get("supportedGenerationMethods", [])]
        token = d.get("nextPageToken")
        if not token:
            return sorted(names)
