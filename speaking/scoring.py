"""Stage A scoring: hand-written rules + LLM bands -> per-criterion bands with ranges.

Everything here is a starting guess, to be replaced by a model fitted on teacher-scored answers
(Stage B, see docs/PLAN.md 2.6). Bands are labelled experimental in the UI.
"""
from __future__ import annotations

import statistics

MIN_WORDS_FOR_BAND = 15
MIN_SPEECH_S_FOR_BAND = 8.0


def half(x: float) -> float:
    """Round to the nearest half band and clamp to 1..9."""
    return max(1.0, min(9.0, round(x * 2) / 2))


def fluency_rule_band(f: dict) -> tuple[float, list[str]]:
    """Band from measured delivery only (speed, pauses, fillers, repetitions). Returns (band, reasons)."""
    minutes = max(f["duration_s"], 1.0) / 60
    words = max(f["n_words"], 1)
    band, why = 9.0, []

    wpm = f["wpm"]
    if wpm < 70:
        band -= 3; why.append(f"very slow speech ({wpm:.0f} wpm)")
    elif wpm < 90:
        band -= 2; why.append(f"slow speech ({wpm:.0f} wpm)")
    elif wpm < 110:
        band -= 1; why.append(f"somewhat slow speech ({wpm:.0f} wpm)")
    elif wpm > 210:
        band -= 0.5; why.append(f"very fast speech ({wpm:.0f} wpm)")

    mid = f["mid_clause_pauses"] / minutes
    if mid > 6:
        band -= 2; why.append(f"frequent mid-sentence pauses ({f['mid_clause_pauses']})")
    elif mid > 3:
        band -= 1; why.append(f"several mid-sentence pauses ({f['mid_clause_pauses']})")
    elif mid > 1.5:
        band -= 0.5; why.append(f"some mid-sentence pauses ({f['mid_clause_pauses']})")

    long_ = f["long_pause_count"] / minutes
    if long_ > 3:
        band -= 1; why.append(f"many pauses over 1 s ({f['long_pause_count']})")
    elif long_ > 1:
        band -= 0.5; why.append(f"pauses over 1 s ({f['long_pause_count']})")

    fr = f["filler_rate"]
    if fr > 10:
        band -= 1.5; why.append(f"many fillers ({f['n_fillers']}, {fr:.0f} per 100 words)")
    elif fr > 6:
        band -= 1; why.append(f"frequent fillers ({f['n_fillers']})")
    elif fr > 3:
        band -= 0.5; why.append(f"some fillers ({f['n_fillers']})")

    rep = 100 * (f["n_repetitions"] + f["n_cutoffs"]) / words
    if rep > 6:
        band -= 1; why.append(f"frequent repetition/self-correction ({f['n_repetitions'] + f['n_cutoffs']})")
    elif rep > 3:
        band -= 0.5; why.append(f"some repetition/self-correction ({f['n_repetitions'] + f['n_cutoffs']})")

    return half(max(band, 3.0)), why or ["smooth delivery with no measured problems"]


def enough_evidence(f: dict) -> bool:
    return f["n_words"] >= MIN_WORDS_FOR_BAND and f["speech_time_s"] >= MIN_SPEECH_S_FOR_BAND


def combine(samples: list[dict], f: dict) -> dict:
    """Median of LLM samples per criterion, blended with the rule band for fluency.

    Returns {criterion: {"band", "low", "high", "llm_bands", ...}} and an "overall" entry
    (mean of the scored criteria; pronunciation pending).
    """
    out: dict = {}
    for crit in ("fluency_coherence", "lexical_resource", "grammar"):
        vals = [half(float(s[crit]["band"])) for s in samples]
        med = half(statistics.median(vals))   # an even number of samples can give a quarter band
        spread = (max(vals) - min(vals)) if len(vals) > 1 else 0.0
        out[crit] = {"llm_bands": vals, "llm_median": med, "spread": spread}

    # The judge already sees the measured numbers, so its band leads. The delivery rule only acts as a
    # guard: when measured delivery is clearly worse than the judge's band, pull it down half a band.
    # It never raises the band (a smooth but very short answer must not score high on fluency).
    rule, why = fluency_rule_band(f)
    fc = out["fluency_coherence"]
    fc["rule_band"], fc["rule_reasons"] = rule, why
    fc["band"] = fc["llm_median"] - 0.5 if rule <= fc["llm_median"] - 1.0 else fc["llm_median"]
    fc["rule_applied"] = fc["band"] != fc["llm_median"]
    for crit in ("lexical_resource", "grammar"):
        out[crit]["band"] = out[crit]["llm_median"]

    for crit in ("fluency_coherence", "lexical_resource", "grammar"):
        c = out[crit]
        width = 0.5 if c["spread"] >= 1.0 else 0.0
        c["low"], c["high"] = half(c["band"] - width), half(c["band"] + width)
        if c["low"] == c["high"]:
            c["high"] = half(c["band"] + 0.5) if c["band"] < 9 else c["band"]   # always show a range

    bands = [out[c]["band"] for c in ("fluency_coherence", "lexical_resource", "grammar")]
    overall = sum(bands) / len(bands)
    out["overall"] = {"band": half(overall), "low": half(overall - 0.5), "high": half(overall + 0.5),
                      "criteria_scored": 3, "criteria_total": 4}
    return out
