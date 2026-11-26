"""Fluency features from ASR word timings + VAD speech segments.

Pauses come from VAD silences (ASR alignment tends to stretch words over silence), placed
between the words they interrupt. A pause after sentence-final or clause punctuation is a
"boundary" pause (natural); any other is "mid-clause" (word searching). Thresholds are starting
guesses; tune them on real recordings.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from ..asr.base import Transcript, Word

BOUNDARY_PUNCT = (".", "?", "!", ",", ";", ":")


@dataclass
class FluencyConfig:
    min_pause_s: float = 0.25      # silence shorter than this is normal articulation
    long_pause_s: float = 1.0      # a clearly noticeable hesitation
    run_break_s: float = 0.5       # pauses at least this long end a "fluent run"


@dataclass
class Pause:
    start: float
    end: float
    duration: float
    before_word: int               # index into Transcript.words of the word after the pause
    kind: str                      # boundary | mid_clause
    filled: bool = False           # a filler follows straight after (e.g. pause then "[UM]")


@dataclass
class FluencyFeatures:
    duration_s: float              # first word start -> last word end
    response_delay_s: float        # recording start -> first word
    speech_time_s: float           # VAD speech inside the answer span
    n_words: int                   # lexical words (no fillers/events)
    wpm: float                     # n_words per minute of answer time
    articulation_wpm: float        # n_words per minute of speech time (pauses removed)
    n_fillers: int
    filler_rate: float             # fillers per 100 words
    n_cutoffs: int
    n_repetitions: int             # immediately repeated words / bigrams ("I I", "I mean I mean")
    pause_count: int
    long_pause_count: int
    mid_clause_pauses: int
    boundary_pauses: int
    mean_pause_s: float
    total_pause_s: float
    longest_run_s: float           # longest stretch of speech without a pause >= run_break_s
    pauses: list[Pause] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _lexical(words: list[Word]) -> list[int]:
    return [i for i, w in enumerate(words) if w.kind in ("word", "cutoff")]


def count_repetitions(words: list[Word]) -> int:
    """Immediate repeats of a word or two-word phrase, ignoring fillers in between."""
    toks = [words[i].norm for i in _lexical(words) if words[i].kind == "word" and words[i].norm]
    n, i = 0, 1
    while i < len(toks):
        if i >= 3 and toks[i - 1] == toks[i - 3] and toks[i] == toks[i - 2] and toks[i] != toks[i - 1]:
            n += 1          # "i mean i mean"
            i += 1
            continue
        if toks[i] == toks[i - 1] and toks[i] not in {"that", "had", "very", "really", "so"}:
            n += 1          # "i i", "the the" (allow common legit doubles)
        i += 1
    return n


def find_pauses(words: list[Word], segments: list[tuple[float, float]], cfg: FluencyConfig) -> list[Pause]:
    """Silences between VAD speech segments that fall inside the answer, attached to word positions."""
    if not words:
        return []
    first, last = words[0].start, words[-1].end
    pauses = []
    for (_, s_end), (n_start, _) in zip(segments, segments[1:]):
        gap = n_start - s_end
        if gap < cfg.min_pause_s or n_start <= first or s_end >= last:
            continue
        # the word after the pause: first word whose midpoint lies after the silence midpoint
        mid = (s_end + n_start) / 2
        nxt = next((i for i, w in enumerate(words) if (w.start + w.end) / 2 > mid), len(words) - 1)
        prev = words[nxt - 1] if nxt > 0 else None
        boundary = prev is not None and prev.text.rstrip().endswith(BOUNDARY_PUNCT)
        pauses.append(Pause(round(s_end, 3), round(n_start, 3), round(gap, 3), nxt,
                            "boundary" if boundary else "mid_clause", words[nxt].kind == "filler"))
    return pauses


def snap_to_vad(words: list[Word], segments: list[tuple[float, float]]) -> list[Word]:
    """Move word edges that fall inside a VAD silence onto the nearest speech boundary.

    Cross-attention alignment tends to stretch words over neighbouring silence (e.g. the first
    word starting at 0.0 s although speech begins at 1.0 s). Returns new Word objects.
    """
    if not segments:
        return list(words)

    def in_silence(t: float):
        """(prev_speech_end, next_speech_start) if t lies in a silence, else None."""
        prev_end = 0.0
        for s, e in segments:
            if t < s:
                return prev_end, s
            if t <= e:
                return None
            prev_end = e
        return prev_end, float("inf")

    out = []
    for w in words:
        start, end = w.start, w.end
        gap = in_silence(start)
        if gap and gap[1] < end:
            start = gap[1]                      # word starts at the next speech onset
        gap = in_silence(end)
        if gap and gap[0] > start:
            end = gap[0]                        # word ends where speech stopped
        out.append(Word(w.text, round(start, 3), round(max(end, start), 3), w.prob, w.kind))
    return out


def compute(tr: Transcript, segments: list[tuple[float, float]], cfg: FluencyConfig | None = None) -> FluencyFeatures:
    cfg = cfg or FluencyConfig()
    words = snap_to_vad(tr.words, segments)
    if not words:
        return FluencyFeatures(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)

    first, last = words[0].start, words[-1].end
    duration = max(last - first, 1e-6)
    speech = sum(max(0.0, min(e, last) - max(s, first)) for s, e in segments) or duration
    n_words = sum(w.kind == "word" for w in words)
    n_fill = sum(w.kind == "filler" for w in words)
    pauses = find_pauses(words, segments, cfg)

    # longest run: answer span split at pauses >= run_break_s
    cuts = [first] + [x for p in pauses if p.duration >= cfg.run_break_s for x in (p.start, p.end)] + [last]
    runs = [cuts[i + 1] - cuts[i] for i in range(0, len(cuts) - 1, 2)]

    total_pause = sum(p.duration for p in pauses)
    return FluencyFeatures(
        duration_s=round(duration, 2),
        response_delay_s=round(first, 2),
        speech_time_s=round(speech, 2),
        n_words=n_words,
        wpm=round(n_words / duration * 60, 1),
        articulation_wpm=round(n_words / speech * 60, 1),
        n_fillers=n_fill,
        filler_rate=round(100 * n_fill / max(n_words, 1), 1),
        n_cutoffs=sum(w.kind == "cutoff" for w in words),
        n_repetitions=count_repetitions(words),
        pause_count=len(pauses),
        long_pause_count=sum(p.duration >= cfg.long_pause_s for p in pauses),
        mid_clause_pauses=sum(p.kind == "mid_clause" for p in pauses),
        boundary_pauses=sum(p.kind == "boundary" for p in pauses),
        mean_pause_s=round(total_pause / len(pauses), 2) if pauses else 0.0,
        total_pause_s=round(total_pause, 2),
        longest_run_s=round(max(runs), 2) if runs else round(duration, 2),
        pauses=pauses,
    )
