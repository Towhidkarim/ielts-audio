"""Compare Scribe (via OpenRouter) with the stored CrisperWhisper analysis of saved test answers.

For every data/tests/<id>/answers/<n>/ that has a result.json, runs the full analysis with Scribe
and prints the transcripts side by side plus the fluency numbers that matter for grading.
Writes the Scribe analyses to data/compare/<test>_<n>.scribe.json (gitignored with data/).

Usage: .venv/Scripts/python tools/compare_asr.py [test_id ...]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from speaking.asr import get_asr  # noqa: E402
from speaking.pipeline import analyze_answer  # noqa: E402

KEYS = ["n_words", "wpm", "n_fillers", "n_repetitions", "n_cutoffs", "mid_clause_pauses", "long_pause_count",
        "longest_run_s"]


def marked(words):
    return " ".join(w["text"] if w["kind"] == "word" else f"<{w['text']}>" for w in words)


def main() -> int:
    asr = get_asr("scribe")
    tests = sys.argv[1:] or [p.name for p in sorted((ROOT / "data/tests").iterdir())]
    out_dir = ROOT / "data/compare"
    out_dir.mkdir(parents=True, exist_ok=True)
    totals = {"crisper": dict.fromkeys(KEYS, 0.0), "scribe": dict.fromkeys(KEYS, 0.0)}
    cost = 0.0
    n = 0
    for tid in tests:
        for a in sorted((ROOT / "data/tests" / tid / "answers").glob("*"), key=lambda p: int(p.name)):
            res = a / "result.json"
            if not res.exists():
                continue
            old = json.loads(res.read_text(encoding="utf-8"))
            new = analyze_answer(str(a / "audio.wav"), asr).to_dict()
            (out_dir / f"{tid}_{a.name}.scribe.json").write_text(json.dumps(new, indent=1), encoding="utf-8")
            cost += new["verbatim"]["meta"].get("cost_usd") or 0.0
            n += 1
            print(f"\n=== {tid} answer {a.name}  ({old['fluency']['duration_s']:.0f} s)")
            print(f"  crisper: {marked(old['words'])}")
            print(f"  scribe : {marked(new['words'])}")
            row = []
            for k in KEYS:
                c, s = old["fluency"].get(k, 0) or 0, new["fluency"].get(k, 0) or 0
                totals["crisper"][k] += c
                totals["scribe"][k] += s
                row.append(f"{k}={c:g}/{s:g}" if c == s else f"{k}={c:g}/{s:g} *")
            print("  crisper/scribe: " + "  ".join(row))
            print(f"  scribe request {new['timings']['asr_verbatim']} s")
    print(f"\n=== totals over {n} answers (crisper / scribe)")
    for k in KEYS:
        print(f"  {k:20s} {totals['crisper'][k]:8.1f} {totals['scribe'][k]:8.1f}")
    print(f"  scribe cost: ${cost:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
