"""Re-run ASR on saved sessions (e.g. after an ASR fix) and overwrite their asr.json transcripts.

Usage: .venv/Scripts/python tools/retranscribe.py [SESSION_ID ...]     (default: all sessions)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import speaking  # noqa: E402,F401

from speaking.asr import get_asr  # noqa: E402

SESSIONS = ROOT / "data" / "sessions"


def main() -> None:
    ids = sys.argv[1:] or sorted(p.name for p in SESSIONS.iterdir() if (p / "audio.wav").exists())
    asr = get_asr()
    for sid in ids:
        d = SESSIONS / sid
        p = d / "asr.json"
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"session": sid}
        for mode in ("verbatim", "intended"):
            if mode == "verbatim" or mode in data:
                data[mode] = asr.transcribe(str(d / "audio.wav"), mode=mode).to_dict()
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{sid}: {data['verbatim']['text'][:90]}")


if __name__ == "__main__":
    main()
