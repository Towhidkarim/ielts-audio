"""Audio loading and voice activity detection (Silero VAD, via faster-whisper's bundled ONNX model)."""
from __future__ import annotations

import numpy as np

SR = 16000


def load_audio(path: str) -> np.ndarray:
    """Decode any audio file to 16 kHz mono float32."""
    from faster_whisper.audio import decode_audio

    return decode_audio(path, sampling_rate=SR)


def speech_segments(audio: np.ndarray, threshold: float = 0.5, min_silence_ms: int = 150,
                    speech_pad_ms: int = 30, min_speech_ms: int = 80) -> list[tuple[float, float]]:
    """Speech intervals in seconds. Small padding so silences are measured close to their true length."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opts = VadOptions(threshold=threshold, min_silence_duration_ms=min_silence_ms,
                      speech_pad_ms=speech_pad_ms, min_speech_duration_ms=min_speech_ms)
    return [(s["start"] / SR, s["end"] / SR) for s in get_speech_timestamps(audio, opts)]
