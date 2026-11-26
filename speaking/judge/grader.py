"""Grade one analysed answer with the LLM judge.

    grade_answer(question, analysis_dict, judge) -> dict (saved as grading.json)

The prompt, band descriptors, anchors and output schemas live in prompts/ and are re-read on every
call, so they can be edited without restarting.

Cost/latency layout per answer: ONE request writes the full feedback; JUDGE_SAMPLES-1 more requests in
parallel return only the three bands (a few tokens each). Bands are the median of all requests. The
system prompt is identical across requests so the provider can cache it. The Bangla summary is made
only when the learner asks for it (bangla_summary()).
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


CRITERIA = ("fluency_coherence", "lexical_resource", "grammar")


def _missing(data: dict, schema: dict) -> list[str]:
    """Required top-level fields that are absent, plus criteria without a numeric band."""
    miss = [k for k in schema.get("required", []) if k not in data]
    for c in CRITERIA:
        if c in data and not isinstance((data[c] or {}).get("band"), (int, float)):
            miss.append(f"{c}.band")
    return miss


def _one(judge: JudgeClient, system: str, user: str, schema: dict, max_tokens: int, tries: int = 2) -> dict:
    """One judge request whose reply must contain every required field (models occasionally drop one)."""
    for attempt in range(tries):
        r = judge.complete_json(system, user, schema, max_tokens=max_tokens)
        miss = _missing(r.data, schema)
        if not miss:
            return {"data": r.data, "model": r.model, "latency_s": r.latency_s, "usage": r.usage}
    raise JudgeError(f"reply missing {', '.join(miss)} after {tries} tries")


BANDS_ONLY = "\n\nBands only: return just the three bands."


def grade_answer(question: dict, analysis: dict, judge: JudgeClient, samples: int | None = None) -> dict:
    """Run the judge N times in parallel, combine bands (median + fluency rule), keep one feedback set."""
    n = samples or int(os.environ.get("JUDGE_SAMPLES", "3"))
    f = analysis["fluency"]
    t0 = time.time()
    if f["n_words"] == 0:
        return {"status": "no_speech", "message": "No speech was detected in this answer.",
                "runtime_s": 0.0}

    system, user = system_prompt(), user_prompt(question, analysis)
    full_schema, band_schema = json.loads(_read("schema.json")), json.loads(_read("schema_bands.json"))
    full, checks, errors = None, [], []
    with ThreadPoolExecutor(max_workers=max(n, 1)) as pool:
        f_full = pool.submit(_one, judge, system, user, full_schema, 4000)
        f_checks = [pool.submit(_one, judge, system, user + BANDS_ONLY, band_schema, 300) for _ in range(n - 1)]
        try:
            full = f_full.result()
        except JudgeError as e:
            errors.append(f"feedback: {e}")
        for fut in f_checks:
            try:
                checks.append(fut.result())
            except JudgeError as e:
                errors.append(f"band check: {e}")
    if full is None:
        raise JudgeError("; ".join(errors) or "judge returned nothing")
    results = [full] + checks

    samples_data = [r["data"] for r in results]
    bands = scoring.combine(samples_data, f)
    rep = full["data"]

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
                  "fallbacks": sum("fallback_from" in r["usage"] for r in results),
                  "cost_usd": round(sum(float(r["usage"].get("cost") or 0) for r in results), 6),
                  "tokens": {"in": sum(int(r["usage"].get("prompt_tokens") or 0) for r in results),
                             "cached": sum(int((r["usage"].get("prompt_tokens_details") or {}).get("cached_tokens")
                                               or 0) for r in results),
                             "out": sum(int(r["usage"].get("completion_tokens") or 0) for r in results)}},
        "transcript_sent": annotate(analysis["words"], f["pauses"]),
        "runtime_s": round(time.time() - t0, 2),
    }


BANGLA_SCHEMA = {"type": "object", "properties": {"bangla_summary": {"type": "string"}}, "required": ["bangla_summary"]}


def bangla_summary(feedback: dict, judge: JudgeClient) -> str:
    """Short Bangla summary of the English feedback, made on demand (one small request)."""
    parts = []
    for c, title in (("fluency_coherence", "Fluency and coherence"), ("lexical_resource", "Vocabulary"),
                     ("grammar", "Grammar")):
        fb = feedback.get(c) or {}
        parts.append(f"{title}: {fb.get('summary', '')} Tip: {fb.get('tip', '')}")
    task = feedback.get("task") or {}
    if task.get("note"):
        parts.append(f"Task: {task['note']}")
    r = judge.complete_json(_read("bangla.md"), "Feedback:\n" + "\n".join(parts), BANGLA_SCHEMA, max_tokens=600)
    return str(r.data.get("bangla_summary", "")).strip()
