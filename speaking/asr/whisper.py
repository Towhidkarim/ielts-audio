"""Baseline: OpenAI Whisper via faster-whisper (CTranslate2), tuned to keep disfluencies."""
from __future__ import annotations

import os
import time

from ..paths import MODELS
from .base import ASR, Transcript, Word, classify

FILLER_PROMPT = "Umm, let me think, uh... I- I mean, well, like, hmm, you know, er, so, um, yeah."


class WhisperASR(ASR):
    def __init__(self, model: str = "large-v3-turbo", device: str = "cuda", compute_type: str | None = None):
        from faster_whisper import WhisperModel

        self.name = f"whisper/{model}"
        compute_type = compute_type or os.environ.get("ASR_COMPUTE_TYPE", "int8_float16" if device == "cuda" else "int8")
        self._model = WhisperModel(model, device=device, compute_type=compute_type,
                                   download_root=str(MODELS / "faster-whisper"))

    def transcribe(self, audio_path: str, mode: str = "verbatim") -> Transcript:
        t = time.time()
        verbatim = mode == "verbatim"
        segments, info = self._model.transcribe(
            audio_path,
            language="en",
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=FILLER_PROMPT if verbatim else None,
        )
        words: list[Word] = []
        for seg in segments:
            for w in seg.words or []:
                tok = w.word.strip()
                words.append(Word(tok, round(w.start, 3), round(w.end, 3), round(w.probability, 3), classify(tok)))
        return Transcript(
            text=" ".join(w.text for w in words),
            words=words,
            model=self.name,
            mode=mode,
            duration_s=round(info.duration, 2),
            runtime_s=round(time.time() - t, 2),
        )
