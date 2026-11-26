"""Single background worker that runs the analysis pipeline, one answer at a time (one GPU).

Answers are analysed while the candidate moves on to the next question. The ASR model is
loaded once at startup ("warming") so the first answer is not slow.
"""
from __future__ import annotations

import logging
import queue
import threading
import traceback

from . import store

log = logging.getLogger("worker")


class AnalysisWorker:
    def __init__(self) -> None:
        self._q: queue.Queue[tuple[str, int]] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="analysis-worker", daemon=True)
        self._asr = None
        self.state = "starting"          # starting | warming | ready | error
        self.current: tuple[str, int] | None = None
        self.load_error: str | None = None

    def start(self) -> None:
        for job in store.pending_answers():
            self._q.put(job)
        self._thread.start()

    def submit(self, test_id: str, index: int) -> None:
        store.set_status(test_id, index, "queued")
        self._q.put((test_id, index))

    @property
    def queue_size(self) -> int:
        return self._q.qsize()

    def _load(self) -> None:
        from speaking.asr import get_asr

        self.state = "warming"
        try:
            self._asr = get_asr()
            self.state = "ready"
            log.info("ASR ready: %s", self._asr.name)
        except Exception as e:  # noqa: BLE001
            self.state, self.load_error = "error", f"{type(e).__name__}: {e}"
            log.exception("ASR failed to load")

    def _run(self) -> None:
        from speaking.pipeline import analyze_answer

        self._load()
        while True:
            test_id, index = self._q.get()
            self.current = (test_id, index)
            try:
                if self._asr is None:
                    raise RuntimeError(f"ASR not available: {self.load_error}")
                store.set_status(test_id, index, "processing")
                wav = store.answer_dir(test_id, index) / "audio.wav"
                result = analyze_answer(str(wav), self._asr).to_dict()
                store.save_result(test_id, index, result)
                store.set_status(test_id, index, "done", duration_s=result["verbatim"]["duration_s"])
            except Exception as e:  # noqa: BLE001
                log.error("analysis failed for %s/%s\n%s", test_id, index, traceback.format_exc())
                store.set_status(test_id, index, "error", error=f"{type(e).__name__}: {e}")
            finally:
                self.current = None
                self._q.task_done()


worker = AnalysisWorker()
