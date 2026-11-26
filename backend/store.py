"""File-based storage for tests and answers.

data/tests/<test_id>/
  test.json
  answers/<index>/
    upload.<ext>      original browser recording (webm/ogg/wav)
    audio.wav         16 kHz mono, what the pipeline reads
    status.json       AnswerState
    result.json       AnswerAnalysis (when done)
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

from .config import TESTS_DIR
from .schemas import AnswerState, Test, TestDetail, TestSummary

_lock = threading.Lock()


def test_dir(test_id: str) -> Path:
    d = (TESTS_DIR / test_id).resolve()
    if d.parent != TESTS_DIR.resolve():
        raise KeyError(test_id)          # path traversal guard
    return d


def answer_dir(test_id: str, index: int) -> Path:
    return test_dir(test_id) / "answers" / str(index)


def save_test(test: Test) -> None:
    d = test_dir(test.id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "test.json").write_text(test.model_dump_json(indent=2), encoding="utf-8")


def load_test(test_id: str) -> Test:
    p = test_dir(test_id) / "test.json"
    if not p.exists():
        raise KeyError(test_id)
    return Test.model_validate_json(p.read_text(encoding="utf-8"))


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def set_status(test_id: str, index: int, status: str, error: str | None = None, duration_s: float | None = None) -> AnswerState:
    d = answer_dir(test_id, index)
    d.mkdir(parents=True, exist_ok=True)
    with _lock:
        prev = get_status(test_id, index)
        st = AnswerState(index=index, status=status, error=error,
                         duration_s=duration_s if duration_s is not None else prev.duration_s, updated=_now())
        (d / "status.json").write_text(st.model_dump_json(), encoding="utf-8")
    return st


def get_status(test_id: str, index: int) -> AnswerState:
    p = answer_dir(test_id, index) / "status.json"
    if not p.exists():
        return AnswerState(index=index, status="missing")
    return AnswerState.model_validate_json(p.read_text(encoding="utf-8"))


def save_upload(test_id: str, index: int, data: bytes, filename: str) -> Path:
    """Store the browser recording and convert it to 16 kHz mono WAV."""
    from speaking.audio import SR, load_audio

    d = answer_dir(test_id, index)
    d.mkdir(parents=True, exist_ok=True)
    for old in ("result.json", "grading.json"):
        (d / old).unlink(missing_ok=True)
    ext = (Path(filename).suffix or ".webm").lower()
    up = d / f"upload{ext}"
    up.write_bytes(data)
    audio = load_audio(str(up))
    if len(audio) < SR // 2:
        raise ValueError("Recording is shorter than half a second.")
    wav = d / "audio.wav"
    sf.write(wav, np.asarray(audio, dtype=np.float32), SR, subtype="PCM_16")
    return wav


def save_result(test_id: str, index: int, result: dict) -> None:
    (answer_dir(test_id, index) / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False),
                                                           encoding="utf-8")


def load_result(test_id: str, index: int) -> dict | None:
    p = answer_dir(test_id, index) / "result.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_grading(test_id: str, index: int, grading: dict) -> None:
    (answer_dir(test_id, index) / "grading.json").write_text(json.dumps(grading, indent=2, ensure_ascii=False),
                                                            encoding="utf-8")


def load_grading(test_id: str, index: int) -> dict | None:
    p = answer_dir(test_id, index) / "grading.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def detail(test_id: str) -> TestDetail:
    t = load_test(test_id)
    return TestDetail(test=t, answers=[get_status(test_id, i.index) for i in t.items])


def list_tests(limit: int = 30) -> list[TestSummary]:
    out = []
    for d in sorted((p for p in TESTS_DIR.iterdir() if (p / "test.json").exists()), reverse=True)[:limit]:
        t = load_test(d.name)
        done = sum(get_status(t.id, i.index).status in ("grading", "done") for i in t.items)
        title = "Full mock test" if t.mode == "full" else f"Practice · {t.items[0].topic}"
        out.append(TestSummary(id=t.id, mode=t.mode, created=t.created, n_items=len(t.items), n_done=done, title=title))
    return out


def pending_answers(statuses: tuple[str, ...] = ("queued", "processing")) -> list[tuple[str, int]]:
    """Answers a previous run left in one of `statuses` (re-queued on startup)."""
    out = []
    for st in TESTS_DIR.glob("*/answers/*/status.json"):
        s = AnswerState.model_validate_json(st.read_text(encoding="utf-8"))
        if s.status in statuses and (st.parent / "audio.wav").exists():
            out.append((st.parent.parent.parent.name, s.index))
    return sorted(out)
