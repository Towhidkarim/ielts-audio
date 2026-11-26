"""Fluency feature math on synthetic word timings and VAD segments."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from speaking.asr.base import Transcript, Word, classify  # noqa: E402
from speaking.features.fluency import FluencyConfig, compute, count_repetitions  # noqa: E402


def words_from(spec):
    """spec: list of (text, start, end)."""
    return [Word(t, s, e, 1.0, classify(t)) for t, s, e in spec]


def tr(spec):
    w = words_from(spec)
    return Transcript(text=" ".join(x.text for x in w), words=w, model="test")


def test_steady_speech_no_pauses():
    spec = [(f"w{i}", 1.0 + i * 0.4, 1.0 + i * 0.4 + 0.35) for i in range(30)]   # 30 words over ~12 s
    t = tr(spec)
    f = compute(t, [(1.0, t.words[-1].end)])
    assert f.n_words == 30
    assert f.pause_count == 0
    assert f.response_delay_s == 1.0
    assert abs(f.wpm - 30 / (t.words[-1].end - 1.0) * 60) < 0.2
    assert f.longest_run_s == f.duration_s


def test_mid_clause_and_boundary_pauses():
    spec = [("I", 0.0, 0.2), ("usually", 0.2, 0.6), ("eat", 0.6, 0.9),          # long silence 0.9-2.2
            ("bread.", 2.2, 2.6),                                               # silence 2.6-3.0
            ("Then", 3.0, 3.3), ("I", 3.3, 3.4), ("go.", 3.4, 3.8)]
    segs = [(0.0, 0.9), (2.2, 2.6), (3.0, 3.8)]
    f = compute(tr(spec), segs)
    assert f.pause_count == 2
    assert f.long_pause_count == 1
    assert [p.kind for p in f.pauses] == ["mid_clause", "boundary"]
    assert f.pauses[0].before_word == 3 and abs(f.pauses[0].duration - 1.3) < 1e-6
    assert f.mid_clause_pauses == 1 and f.boundary_pauses == 1
    assert abs(f.total_pause_s - 1.7) < 1e-6
    # only the 1.3 s pause breaks a run (0.4 s < run_break_s 0.5): runs 0-0.9 and 2.2-3.8 -> 1.6
    assert abs(f.longest_run_s - 1.6) < 1e-6


def test_short_gaps_ignored():
    spec = [("a", 0.0, 0.3), ("b", 0.5, 0.8)]
    f = compute(tr(spec), [(0.0, 0.3), (0.5, 0.8)])   # 0.2 s gap < 0.25 s threshold
    assert f.pause_count == 0


def test_fillers_cutoffs_and_filled_pause():
    spec = [("[UM]", 0.0, 0.4), ("I", 0.5, 0.6), ("th-", 0.6, 0.8), ("think", 0.8, 1.1),
            ("[UH]", 2.0, 2.3), ("yes.", 2.3, 2.6)]
    f = compute(tr(spec), [(0.0, 1.1), (2.0, 2.6)])
    assert f.n_fillers == 2 and f.n_cutoffs == 1 and f.n_words == 3
    assert abs(f.filler_rate - 66.7) < 0.1
    assert f.pause_count == 1 and f.pauses[0].filled


def test_snap_to_vad_trims_leading_silence():
    # alignment puts "I" at 0.0 but speech starts at 1.0; "home." stretched into a silence 3.0-3.6
    spec = [("I", 0.0, 1.3), ("went", 1.3, 1.8), ("home.", 1.8, 3.4), ("Then", 3.6, 4.0)]
    f = compute(tr(spec), [(1.0, 3.0), (3.6, 4.0)])
    assert f.response_delay_s == 1.0
    assert f.pause_count == 1 and abs(f.pauses[0].duration - 0.6) < 1e-6
    assert f.pauses[0].kind == "boundary"


def test_repetitions():
    assert count_repetitions(words_from([("I", 0, 1), ("I", 1, 2), ("went", 2, 3)])) == 1
    assert count_repetitions(words_from([("I", 0, 1), ("mean", 1, 2), ("I", 2, 3), ("mean", 3, 4)])) == 1
    assert count_repetitions(words_from([("I", 0, 1), ("[UH]", 1, 2), ("I", 2, 3)])) == 1   # filler in between
    assert count_repetitions(words_from([("very", 0, 1), ("very", 1, 2)])) == 0               # legit double


def test_empty():
    f = compute(Transcript(text="", words=[], model="test"), [])
    assert f.n_words == 0 and f.pause_count == 0


def test_config_thresholds():
    spec = [("a", 0.0, 0.3), ("b", 0.7, 1.0)]
    segs = [(0.0, 0.3), (0.7, 1.0)]
    assert compute(tr(spec), segs).pause_count == 1
    assert compute(tr(spec), segs, FluencyConfig(min_pause_s=0.5)).pause_count == 0
