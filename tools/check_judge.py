"""Check the configured judge: list models the key can use (Gemini) and send one probe.

Usage:
  .venv/Scripts/python tools/check_judge.py                 # uses JUDGE_PROVIDER / JUDGE_MODEL from .env
  .venv/Scripts/python tools/check_judge.py --list          # Gemini: list callable models
  .venv/Scripts/python tools/check_judge.py --provider gemini --model gemini-2.5-flash
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from speaking.judge import JudgeError, get_judge  # noqa: E402
from speaking.judge.gemini import list_models  # noqa: E402

PROBE_SCHEMA = {
    "type": "object",
    "properties": {"band": {"type": "number"}, "reason": {"type": "string"}},
    "required": ["band", "reason"],
    "additionalProperties": False,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider")
    ap.add_argument("--model")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    load_dotenv()

    if a.list:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            print("GEMINI_API_KEY is not set")
            return 1
        for m in list_models(key):
            print(m)
        return 0

    try:
        j = get_judge(a.provider, a.model)
        r = j.complete_json(
            system="You are a test endpoint. Reply only with the requested JSON.",
            user="Return band 5.5 and reason 'probe'.",
            schema=PROBE_SCHEMA,
            max_tokens=2000,
        )
    except JudgeError as e:
        print(f"FAILED: {e}")
        return 1
    print(f"OK  {r.provider}/{r.model}  {r.latency_s}s  data={r.data}  usage={r.usage}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
