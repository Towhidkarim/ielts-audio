"""Render the same few examiner lines with several local TTS voices for a listening comparison.

Output: content/tts_samples/<engine>_<voice>/<id>.wav
Usage: .venv/Scripts/python tools/tts_samples.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import speaking  # noqa: E402,F401

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

OUT = ROOT / "content" / "tts_samples"
ITEMS = ["ex_intro", "p1_bf_1", "p2_helpful_person"]


KOKORO = [("af_heart", 1.0), ("bf_emma", 1.0), ("bf_isabella", 1.0), ("bm_george", 1.0)]


def texts() -> dict[str, str]:
    q = json.loads((ROOT / "content" / "questions.json").read_text(encoding="utf-8"))
    t = {e["id"]: e["text"] for e in q["examiner_lines"]}
    for g in ("part1_opening_topics", "part1_topics"):
        for topic in q[g]:
            t.update({x["id"]: x["text"] for x in topic["questions"]})
    for c in q["part2_cards"]:
        t[c["id"]] = c["audio_text"]
    return {i: t[i] for i in ITEMS}


def kokoro_all(items: dict[str, str]) -> None:
    from kokoro import KPipeline
    pipes = {"a": KPipeline(lang_code="a"), "b": KPipeline(lang_code="b")}
    for voice, speed in KOKORO:
        d = OUT / f"kokoro_{voice}"
        d.mkdir(parents=True, exist_ok=True)
        for i, text in items.items():
            chunks = [np.asarray(a, dtype=np.float32) for _, _, a in pipes[voice[0]](text, voice=voice, speed=speed)]
            sf.write(d / f"{i}.wav", np.concatenate(chunks), 24000, subtype="PCM_16")
        print("kokoro", voice, "done")



if __name__ == "__main__":
    kokoro_all(texts())
