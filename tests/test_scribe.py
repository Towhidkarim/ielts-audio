"""Scribe adapter post-processing (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from speaking.asr.base import Word  # noqa: E402
from speaking.asr.scribe import _clean, _split_false_start  # noqa: E402


def test_glued_false_start_is_split():
    w = _split_false_start("pla-place", 1.0, 2.0, 0.9)
    assert [(x.text, x.kind) for x in w] == [("pla-", "cutoff"), ("place", "word")]
    assert w[0].start == 1.0 and w[1].end == 2.0 and w[0].end == w[1].start


def test_real_hyphenated_word_stays_whole():
    for tok in ("well-known", "re-enter", "twenty-one,"):
        w = _split_false_start(tok, 0.0, 1.0, None)
        assert len(w) == 1 and w[0].kind == "word"


def test_trailing_dash_is_cutoff():
    assert _split_false_start("it--", 0.0, 0.2, None)[0].kind == "cutoff"


def test_intended_drops_disfluencies():
    ws = [Word("Uh,", 0, 1, kind="filler"), Word("I", 1, 2), Word("I", 2, 3), Word("th-", 3, 4, kind="cutoff"),
          Word("think", 4, 5), Word("[car honking]", 5, 6, kind="event"), Word("so.", 6, 7)]
    assert " ".join(w.text for w in _clean(ws)) == "I think so."
