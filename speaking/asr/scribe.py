"""ElevenLabs Scribe v2 through OpenRouter's speech-to-text endpoint (cloud: the audio leaves the machine).

One request per file returns the verbatim transcript with word timings and a confidence per word.
OpenRouter does not expose Scribe's `no_verbatim` switch, so the "intended" (clean) transcript is
derived locally from the verbatim one: fillers, vocal events, cut-off words and immediate word
repetitions are dropped. The verbatim response is cached per file, so asking for both modes costs
one request.
"""
from __future__ import annotations

import base64
import os
import re
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

from .base import ASR, Transcript, Word, classify

API = "https://openrouter.ai/api/v1/audio/transcriptions"


class ScribeError(RuntimeError):
    pass


class ScribeASR(ASR):
    def __init__(self, model: str = "elevenlabs/scribe-v2", timeout_s: float = 120, max_retries: int = 2):
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        self._key = os.environ.get("OPENROUTER_API_KEY")
        if not self._key:
            raise ScribeError("OPENROUTER_API_KEY is not set (add it to .env)")
        self.model = model
        self.name = f"openrouter/{model}"
        self.timeout_s, self.max_retries = timeout_s, max_retries
        self._cache: dict[tuple[str, float], tuple[dict, float]] = {}

    # ------------------------------------------------------------ request
    def _request(self, audio_path: str) -> tuple[dict, float]:
        key = (audio_path, os.path.getmtime(audio_path))
        if key in self._cache:
            return self._cache[key]
        p = Path(audio_path)
        body = {
            "model": self.model,
            "input_audio": {"data": base64.b64encode(p.read_bytes()).decode(), "format": p.suffix.lstrip(".") or "wav"},
            "language": "en",
            "response_format": "verbose_json",
            "timestamp_granularities": ["word"],
        }
        t, err = time.time(), None
        for attempt in range(self.max_retries + 1):
            try:
                r = requests.post(API, headers={"Authorization": f"Bearer {self._key}"}, json=body,
                                  timeout=self.timeout_s)
            except requests.RequestException as e:
                err = f"network error: {type(e).__name__}: {e}"
            else:
                if r.ok:
                    out = (r.json(), round(time.time() - t, 2))
                    self._cache = {key: out}          # keep only the latest file
                    return out
                err = f"HTTP {r.status_code}: {r.text[:300]}"
                if r.status_code in (400, 401, 402, 403, 404):
                    break
            time.sleep(1.5 * (attempt + 1))
        raise ScribeError(f"Scribe transcription failed: {err}")

    # ------------------------------------------------------------ transcribe
    def transcribe(self, audio_path: str, mode: str = "verbatim") -> Transcript:
        if mode not in ("verbatim", "intended"):
            raise ValueError(f"mode must be verbatim or intended, not {mode!r}")
        data, runtime = self._request(audio_path)
        words: list[Word] = []
        for w in data.get("words") or []:
            tok = (w.get("word") or w.get("text") or "").strip()
            if not tok:
                continue
            # Scribe writes audio events in round brackets: "(laughter)"
            tok = re.sub(r"^\((.+)\)$", r"[\1]", tok)
            conf = w.get("confidence")
            prob = None if conf is None else round(float(conf), 3)
            words.extend(_split_false_start(tok, float(w["start"]), float(w["end"]), prob))
        if mode == "intended":
            words = _clean(words)
        return Transcript(
            text=" ".join(w.text for w in words),
            words=words,
            model=self.name,
            mode=mode,
            language=str(data.get("language") or "en")[:2],
            duration_s=round(float(data.get("duration") or 0.0), 2),
            runtime_s=runtime if mode == "verbatim" else 0.0,
            meta={"cost_usd": (data.get("usage") or {}).get("cost")} if mode == "verbatim" else {},
        )


_GLUED = re.compile(r"^([A-Za-z']+)-+([A-Za-z']+)(\W*)$")


def _split_false_start(tok: str, start: float, end: float, prob: float | None) -> list[Word]:
    """Scribe sometimes glues a false start to the word that follows: "pla-place". Split it into a
    cut-off and the word, sharing the time by length. A real hyphenated word ("well-known") stays whole
    because its first part is not the beginning of its second part."""
    m = _GLUED.match(tok)
    if m and len(m.group(1)) < len(m.group(2)) and m.group(2).lower().startswith(m.group(1).lower()):
        cut, word = m.group(1) + "-", m.group(2) + m.group(3)
        mid = start + (end - start) * len(cut) / (len(cut) + len(word))
        return [Word(cut, round(start, 3), round(mid, 3), prob, "cutoff"),
                Word(word, round(mid, 3), round(end, 3), prob, classify(word))]
    return [Word(tok, round(start, 3), round(end, 3), prob, classify(tok))]


def _clean(words: list[Word]) -> list[Word]:
    """Drop fillers, events, cut-offs and an immediately repeated word ("I I think" -> "I think")."""
    out: list[Word] = []
    for w in words:
        if w.kind != "word":
            continue
        if out and w.norm and w.norm == out[-1].norm:
            out[-1] = w                     # keep the later copy (it carries the punctuation)
            continue
        out.append(w)
    return out
