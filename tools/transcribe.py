"""Transcribe a WAV from the command line and print words with timings.

Usage: .venv/Scripts/python tools/transcribe.py path/to/audio.wav [--backend crisper|whisper] [--model turbo] [--mode verbatim|intended]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import speaking  # noqa: E402,F401

from speaking.asr import get_asr  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--backend")
    ap.add_argument("--model")
    ap.add_argument("--mode", default="verbatim")
    a = ap.parse_args()
    asr = get_asr(a.backend, a.model)
    tr = asr.transcribe(a.audio, mode=a.mode)
    print(f"{tr.model}  mode={tr.mode}  audio={tr.duration_s}s  runtime={tr.runtime_s}s")
    print(tr.text)
    for w in tr.words:
        p = f"{w.prob:.2f}" if w.prob is not None else "  - "
        print(f"  {w.start:6.2f}-{w.end:6.2f}  {p}  {w.kind:7}  {w.text}")


if __name__ == "__main__":
    main()
