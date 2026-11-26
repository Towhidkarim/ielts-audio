"""Check which judge models the OpenRouter key can use.

Reads OPENROUTER_API_KEY from .env (never prints it). For each candidate model it
sends one tiny request asking for a JSON object and reports: reachable, whether
structured output (json_schema) worked, latency, and token cost reported.

Usage: .venv/Scripts/python tools/check_openrouter.py [extra/model-id ...]
"""
import json
import os
import sys
import time

import requests
from dotenv import load_dotenv

BASE = "https://openrouter.ai/api/v1"
CANDIDATES = [
    "anthropic/claude-haiku-5.5",
    "anthropic/claude-sonnet-5.5",
]
GEMINI_HINTS = ("google/gemini",)

SCHEMA = {
    "name": "probe",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"band": {"type": "number"}, "reason": {"type": "string"}},
        "required": ["band", "reason"],
        "additionalProperties": False,
    },
}


def main() -> int:
    load_dotenv()
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        print("OPENROUTER_API_KEY not found. Put it in .env as OPENROUTER_API_KEY=...")
        return 1
    h = {"Authorization": f"Bearer {key}"}

    info = requests.get(f"{BASE}/key", headers=h, timeout=30)
    print(f"key status: HTTP {info.status_code}")
    if info.ok:
        d = info.json().get("data", {})
        print(f"  limit: {d.get('limit')}  usage: {d.get('usage')}  free tier: {d.get('is_free_tier')}")

    models = requests.get(f"{BASE}/models", headers=h, timeout=60).json().get("data", [])
    ids = {m["id"]: m for m in models}
    print(f"models listed: {len(ids)}")
    for mid in sorted(i for i in ids if i.startswith(("anthropic/claude-haiku", "anthropic/claude-sonnet"))):
        print(f"  {mid}")
    gem = sorted(i for i in ids if i.startswith(GEMINI_HINTS))
    print("gemini models listed:")
    for mid in gem:
        print(f"  {mid}")

    to_test = CANDIDATES + sys.argv[1:]
    # also test the newest-looking gemini flash model, if listed
    flash = [g for g in gem if "flash" in g and "image" not in g and "audio" not in g]
    if flash:
        to_test.append(flash[-1])

    print("\nprobe calls (one tiny request each):")
    for mid in to_test:
        if mid not in ids:
            print(f"  {mid}: not in model list")
            continue
        body = {
            "model": mid,
            "max_tokens": 200,
            "messages": [{"role": "user", "content": "Return band 5.5 and reason 'probe'."}],
            "response_format": {"type": "json_schema", "json_schema": SCHEMA},
        }
        t = time.time()
        r = requests.post(f"{BASE}/chat/completions", headers=h, json=body, timeout=120)
        dt = time.time() - t
        if not r.ok:
            print(f"  {mid}: HTTP {r.status_code} {r.text[:200]}")
            continue
        out = r.json()
        txt = out["choices"][0]["message"].get("content") or ""
        try:
            parsed = json.loads(txt)
            ok = isinstance(parsed, dict) and "band" in parsed
        except json.JSONDecodeError:
            ok = False
        print(f"  {mid}: OK {dt:.1f}s  structured_json={'yes' if ok else 'NO'}  usage={out.get('usage')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
