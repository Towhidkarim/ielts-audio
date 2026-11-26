"""Stage A scoring rules."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from speaking import scoring  # noqa: E402


def feats(**kw):
    base = dict(duration_s=30.0, speech_time_s=28.0, n_words=75, wpm=150.0, mid_clause_pauses=0,
                long_pause_count=0, filler_rate=0.0, n_fillers=0, n_repetitions=0, n_cutoffs=0)
    base.update(kw)
    return base


def sample(fc, lr, gr):
    return {"fluency_coherence": {"band": fc}, "lexical_resource": {"band": lr}, "grammar": {"band": gr}}


def test_half_rounding_and_clamp():
    assert scoring.half(6.24) == 6.0
    assert scoring.half(6.26) == 6.5
    assert scoring.half(12) == 9.0 and scoring.half(-1) == 1.0


def test_smooth_delivery_rule_is_high():
    band, why = scoring.fluency_rule_band(feats())
    assert band == 9.0 and why


def test_hesitant_delivery_rule_is_low():
    band, _ = scoring.fluency_rule_band(feats(wpm=80, mid_clause_pauses=5, long_pause_count=4,
                                              filler_rate=12, n_fillers=9, n_repetitions=4))
    assert band <= 4.0


def test_median_of_samples():
    out = scoring.combine([sample(6, 6, 6), sample(6.5, 6, 5.5), sample(7, 6, 6)], feats())
    assert out["fluency_coherence"]["llm_median"] == 6.5
    assert out["lexical_resource"]["band"] == 6.0
    assert out["grammar"]["band"] == 6.0


def test_two_samples_round_to_half_band():
    out = scoring.combine([sample(6, 6, 6.5), sample(6, 6, 6)], feats())
    assert out["grammar"]["band"] in (6.0, 6.5)
    assert out["grammar"]["band"] * 2 == int(out["grammar"]["band"] * 2)


def test_rule_never_raises_fluency():
    # smooth but judge says 6 (e.g. very short answer): stays 6, not inflated by the rule's 9
    out = scoring.combine([sample(6, 6, 6)] * 3, feats())
    assert out["fluency_coherence"]["band"] == 6.0
    assert not out["fluency_coherence"]["rule_applied"]


def test_rule_pulls_fluency_down_when_delivery_is_worse():
    out = scoring.combine([sample(7, 6, 6)] * 3, feats(wpm=85, mid_clause_pauses=4, long_pause_count=3))
    assert out["fluency_coherence"]["band"] == 6.5
    assert out["fluency_coherence"]["rule_applied"]


def test_range_widens_with_disagreement():
    out = scoring.combine([sample(5, 5, 5), sample(6, 6, 6), sample(6, 6, 6)], feats())
    assert out["lexical_resource"]["low"] == 5.5 and out["lexical_resource"]["high"] == 6.5


def test_overall_and_evidence_gate():
    out = scoring.combine([sample(6, 6, 7)] * 3, feats())
    assert out["overall"]["band"] == 6.5 and out["overall"]["criteria_scored"] == 3
    assert scoring.enough_evidence(feats())
    assert not scoring.enough_evidence(feats(n_words=8))
