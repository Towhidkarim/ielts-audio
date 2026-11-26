"""Per-answer analysis: the single entry point the API (and later the production worker) calls.

    analyze_answer(wav_path, asr) -> AnswerAnalysis

Steps: verbatim + intended transcription -> VAD -> fluency features (with word timings snapped
to VAD). Grading (LLM judge) and pronunciation slot in here as further steps.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass

from .asr import ASR, Transcript
from .audio import load_audio, speech_segments
from .features import fluency


@dataclass
class AnswerAnalysis:
    verbatim: dict             # Transcript.to_dict() with raw ASR timings
    intended: dict | None
    words: list[dict]          # display words: VAD-snapped timings
    vad_segments: list[list[float]]
    fluency: dict              # FluencyFeatures.to_dict() incl. pauses
    timings: dict              # seconds per step

    def to_dict(self) -> dict:
        return asdict(self)


def _word_dicts(words) -> list[dict]:
    return [{"text": w.text, "kind": w.kind, "start": w.start, "end": w.end, "prob": w.prob} for w in words]


def analyze_answer(wav_path: str, asr: ASR, with_intended: bool = True) -> AnswerAnalysis:
    t = {}
    t0 = time.time()
    verb: Transcript = asr.transcribe(wav_path, mode="verbatim")
    t["asr_verbatim"] = round(time.time() - t0, 2)

    inten = None
    if with_intended:
        t0 = time.time()
        try:
            inten = asr.transcribe(wav_path, mode="intended").to_dict()
        except (NotImplementedError, ValueError):
            inten = None
        t["asr_intended"] = round(time.time() - t0, 2)

    t0 = time.time()
    segs = speech_segments(load_audio(wav_path))
    feats = fluency.compute(verb, segs)
    words = fluency.snap_to_vad(verb.words, segs)
    t["vad_fluency"] = round(time.time() - t0, 2)

    return AnswerAnalysis(
        verbatim=verb.to_dict(),
        intended=inten,
        words=_word_dicts(words),
        vad_segments=[[round(s, 3), round(e, 3)] for s, e in segs],
        fluency=feats.to_dict(),
        timings=t,
    )
