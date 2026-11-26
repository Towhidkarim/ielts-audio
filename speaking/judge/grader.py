"""Grade one analysed answer with the LLM judge.

    grade_answer(question, analysis_dict, judge) -> dict (saved as grading.json)

The prompt, band descriptors, anchors and output schema live in prompts/ and are re-read on every
call, so they can be edited without restarting. Only the transcript and numbers leave the machine.
"""
from __future__ import annotations

import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import scoring
from .base import JudgeClient, JudgeError

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
LOW_CONF = 0.5          # words below this ASR confidence are shown as [?word]


def _read(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def system_prompt() -> str:
    return "\n\n".join([_read("system.md"), _read("band_descriptors.md"), _read("anchors.md")])


def annotate(words: list[dict], pauses: list[dict]) -> str:
    """Verbatim transcript with fillers spelled out, pauses inline and low-confidence words marked."""
    by_word = {p["before_word"]: p for p in pauses}
    out = []
    for i, w in enumerate(words):
        if i in by_word:
            out.append(f"(pause {by_word[i]['duration']:.1f}s)")
        t = w["text"]
        if w["kind"] in ("filler", "event"):
            t = t.strip("[]").lower()
        elif w.get("prob") is not None and w["prob"] < LOW_CONF:
            t = f"[?{t}]"
        out.append(t)
    return " ".join(out)


def question_block(q: dict) -> str:
    if q.get("kind") == "cue_card" and q.get("cue_card"):
        c = q["cue_card"]
        bullets = "\n".join(f"  - {b}" for b in c["bullets"])
        return f"Part 2 cue card:\n{c['prompt']}\nYou should say:\n{bullets}\n{c['final']}"
    return f"Part {q['part']} question: {q['text']}"


def user_prompt(q: dict, a: dict) -> str:
    f = a["fluency"]
    numbers = (
        f"- answer length: {f['n_words']} words in {f['duration_s']:.1f} s (speech {f['speech_time_s']:.1f} s)\n"
        f"- speaking speed: {f['wpm']:.0f} words/min overall, {f['articulation_wpm']:.0f} while speaking\n"
        f"- pauses >= 0.25 s: {f['pause_count']} ({f['mid_clause_pauses']} mid-sentence, "
        f"{f['boundary_pauses']} between sentences/clauses), {f['long_pause_count']} longer than 1 s, "
        f"total pause time {f['total_pause_s']:.1f} s\n"
        f"- fillers: {f['n_fillers']} ({f['filler_rate']:.1f} per 100 words)\n"
        f"- repetitions: {f['n_repetitions']}, cut-off words: {f['n_cutoffs']}\n"
        f"- longest stretch without a pause >= 0.5 s: {f['longest_run_s']:.1f} s\n"
        f"- time before starting to speak: {f['response_delay_s']:.1f} s"
    )
    return (
        f"{question_block(q)}\n\n"
        f"Verbatim transcript:\n\"\"\"\n{annotate(a['words'], f['pauses'])}\n\"\"\"\n\n"
        f"Measured fluency:\n{numbers}\n"
    )


def _one(judge: JudgeClient, system: str, user: str, schema: dict) -> dict:
    r = judge.complete_json(system, user, schema, max_tokens=8000)
    return {"data": r.data, "model": r.model, "latency_s": r.latency_s, "usage": r.usage}


def grade_answer(question: dict, analysis: dict, judge: JudgeClient, samples: int | None = None) -> dict:
    """Run the judge N times in parallel, combine bands (median + fluency rule), keep one feedback set."""
    n = samples or int(os.environ.get("JUDGE_SAMPLES", "3"))
    f = analysis["fluency"]
    t0 = time.time()
    if f["n_words"] == 0:
        return {"status": "no_speech", "message": "No speech was detected in this answer.",
                "runtime_s": 0.0}

    system, user, schema = system_prompt(), user_prompt(question, analysis), json.loads(_read("schema.json"))
    results, errors = [], []
    with ThreadPoolExecutor(max_workers=n) as pool:
        for fut in [pool.submit(_one, judge, system, user, schema) for _ in range(n)]:
            try:
                results.append(fut.result())
            except JudgeError as e:
                errors.append(str(e))
    if not results:
        raise JudgeError("; ".join(errors) or "judge returned nothing")

    samples_data = [r["data"] for r in results]
    bands = scoring.combine(samples_data, f)
    # feedback text from the sample whose bands sit closest to the medians
    med = {c: statistics.median(float(s[c]["band"]) for s in samples_data)
           for c in ("fluency_coherence", "lexical_resource", "grammar")}
    rep = min(samples_data, key=lambda s: sum(abs(float(s[c]["band"]) - m) for c, m in med.items()))

    enough = scoring.enough_evidence(f)
    return {
        "status": "graded" if enough else "too_short",
        "message": None if enough else (
            f"Only {f['n_words']} words / {f['speech_time_s']:.0f} s of speech: too little for a reliable band. "
            "Feedback is still shown."),
        "bands": bands,
        "feedback": rep,
        "judge": {"models": sorted({r["model"] for r in results}), "samples": len(results), "errors": errors,
                  "latency_s": [r["latency_s"] for r in results],
                  "fallbacks": sum("fallback_from" in r["usage"] for r in results)},
        "transcript_sent": annotate(analysis["words"], f["pauses"]),
        "runtime_s": round(time.time() - t0, 2),
    }
