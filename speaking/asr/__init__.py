"""Pick the ASR backend from config.

Environment (.env):
  ASR_BACKEND = scribe | crisper | whisper   (default: scribe)
  ASR_MODEL   = model size/id         (scribe: elevenlabs/scribe-v2; crisper: turbo|medium|small|large;
                                       whisper: large-v3-turbo ...)
"""
from __future__ import annotations

import os

from .base import ASR, Transcript, Word, classify


def get_asr(backend: str | None = None, model: str | None = None) -> ASR:
    backend = (backend or os.environ.get("ASR_BACKEND") or "scribe").lower()
    model = model or os.environ.get("ASR_MODEL")
    if backend == "scribe":
        from .scribe import ScribeASR
        return ScribeASR(model or "elevenlabs/scribe-v2")
    if backend == "crisper":
        from .crisper import CrisperASR
        return CrisperASR(model or "turbo")
    if backend == "whisper":
        from .whisper import WhisperASR
        return WhisperASR(model or "large-v3-turbo")
    raise ValueError(f"unknown ASR_BACKEND {backend!r}; use scribe, crisper or whisper")


__all__ = ["get_asr", "ASR", "Transcript", "Word", "classify"]
