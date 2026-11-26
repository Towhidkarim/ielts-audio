"""Pre-render examiner audio for every item in content/questions.json with Kokoro.

Writes content/audio/<id>.wav (24 kHz mono) plus content/audio/manifest.json.
Existing files are skipped unless their text changed or --force is given.

Usage: .venv/Scripts/python tools/render_tts.py [--voice af_heart] [--speed 1.0] [--force] [--only ID ...]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import speaking  # noqa: E402,F401  (keeps model caches inside the project)

import numpy as np  # noqa: E402
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "content" / "questions.json"
OUT = ROOT / "content" / "audio"
SR = 24000


def collect_items(q: dict) -> list[tuple[str, str]]:
    items = [(e["id"], e["text"]) for e in q["examiner_lines"]]
    for group in ("part1_opening_topics", "part1_topics"):
        for topic in q[group]:
            items += [(x["id"], x["text"]) for x in topic["questions"]]
    for card in q["part2_cards"]:
        items.append((card["id"], card["audio_text"]))
        items.append((card["rounding_off"]["id"], card["rounding_off"]["text"]))
        items += [(x["id"], x["text"]) for x in card["part3"]]
    ids = [i for i, _ in items]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise SystemExit(f"duplicate ids in questions.json: {sorted(dupes)}")
    return items


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()

    from kokoro import KPipeline  # imported late: slow to load

    q = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    items = collect_items(q)
    if args.only:
        items = [it for it in items if it[0] in set(args.only)]

    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    pipe = KPipeline(lang_code=args.voice[0])  # "a" = American, "b" = British (from voice prefix)
    silence = np.zeros(int(0.25 * SR), dtype=np.float32)
    rendered = skipped = 0
    for item_id, text in items:
        sig = hashlib.sha1(f"{text}|{args.voice}|{args.speed}".encode()).hexdigest()[:12]
        wav = OUT / f"{item_id}.wav"
        if not args.force and wav.exists() and manifest.get(item_id, {}).get("sig") == sig:
            skipped += 1
            continue
        chunks = [np.asarray(audio, dtype=np.float32) for _, _, audio in pipe(text, voice=args.voice, speed=args.speed)]
        audio = np.concatenate([silence] + chunks + [silence])
        sf.write(wav, audio, SR, subtype="PCM_16")
        manifest[item_id] = {"text": text, "voice": args.voice, "speed": args.speed,
                             "duration_s": round(len(audio) / SR, 2), "sig": sig}
        rendered += 1
        print(f"{item_id}: {manifest[item_id]['duration_s']}s")

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"done: {rendered} rendered, {skipped} unchanged, {len(items)} total")


if __name__ == "__main__":
    main()
