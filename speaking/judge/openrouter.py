"""OpenRouter adapter (OpenAI-style chat completions with json_schema output)."""
from __future__ import annotations

import requests

from .base import JudgeClient, JudgeError, fatal

API = "https://openrouter.ai/api/v1"


def _strict(schema):
    """Strict json_schema mode needs additionalProperties: false and every property required."""
    if isinstance(schema, dict):
        s = {k: _strict(v) for k, v in schema.items()}
        if s.get("type") == "object" and "properties" in s:
            s["additionalProperties"] = False
            s["required"] = list(s["properties"])
        return s
    if isinstance(schema, list):
        return [_strict(x) for x in schema]
    return schema


class OpenRouterJudge(JudgeClient):
    provider = "openrouter"

    def _call(self, system: str, user: str, schema: dict, max_tokens: int) -> tuple[str, dict]:
        schema = _strict(schema)
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "judge_output", "strict": True, "schema": schema}},
        }
        try:
            r = requests.post(f"{API}/chat/completions", headers={"Authorization": f"Bearer {self._api_key}"},
                              json=body, timeout=self.timeout_s)
        except requests.RequestException as e:
            raise JudgeError(f"network error: {type(e).__name__}: {e}") from e
        if r.status_code in (400, 401, 402, 403, 404):
            raise fatal(f"HTTP {r.status_code}: {r.text[:300]}")
        if not r.ok:
            raise JudgeError(f"HTTP {r.status_code}: {r.text[:300]}")
        out = r.json()
        if "error" in out:
            raise JudgeError(str(out["error"])[:300])
        text = out["choices"][0]["message"].get("content") or ""
        if not text:
            raise JudgeError(f"empty response (finish_reason={out['choices'][0].get('finish_reason')})")
        return text, out.get("usage", {})
