"""Provider-neutral speech-to-text interface.

Every ASR adapter returns the same `Transcript`, so the fluency, pronunciation and
judge stages never depend on which model produced it.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field

# Filler tokens. CrisperWhisper writes them as "[um]" / "[uh]"; Whisper as "um", "uh", "Um,".
FILLERS = {"um", "uh", "er", "erm", "hmm", "mm", "ah", "eh", "uhm", "umm", "uhh"}
_EVENT = re.compile(r"^\[(.+)\]$")


@dataclass
class Word:
    text: str                 # as written by the model, e.g. "th-", "[um]", "morning,"
    start: float              # seconds
    end: float
    prob: float | None = None  # model confidence if the backend provides it
    kind: str = "word"        # word | filler | event | cutoff

    @property
    def norm(self) -> str:
        """Lower-case word without punctuation or brackets, for matching."""
        return re.sub(r"[^\w'-]", "", self.text.lower()).strip("-")


@dataclass
class Transcript:
    text: str
    words: list[Word]
    model: str
    mode: str = "verbatim"    # verbatim | intended
    language: str = "en"
    duration_s: float = 0.0
    runtime_s: float = 0.0
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def classify(token: str) -> str:
    """Tag a raw token as word, filler, vocal event or cut-off word."""
    t = token.strip()
    m = _EVENT.match(t)
    inner = (m.group(1) if m else t).lower().strip(".,!?;:")
    if inner in FILLERS:
        return "filler"
    if m:
        return "event"            # [laughter], [breath], [cough] ...
    if t.rstrip(".,!?;:").endswith("-"):
        return "cutoff"           # "th-", "I-"
    return "word"


class ASR(ABC):
    name: str = "base"

    @abstractmethod
    def transcribe(self, audio_path: str, mode: str = "verbatim") -> Transcript:
        ...
