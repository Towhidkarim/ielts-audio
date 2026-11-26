"""Background processing in two stages.

1. Analysis (GPU): one answer at a time, ASR + VAD + fluency. The ASR model loads once at startup.
2. Grading (network): the LLM judge, several answers in parallel (JUDGE_CONCURRENCY, default 4),
   so a slow or overloaded judge never holds up transcription of the next answer.
"""
from __future__ import annotations

import logging
import os
import queue
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import store

log = logging.getLogger("worker")


class AnalysisWorker:
    def __init__(self) -> None:
        self._q: queue.Queue[tuple[str, int]] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="analysis-worker", daemon=True)
        self._grading = ThreadPoolExecutor(max_workers=int(os.environ.get("JUDGE_CONCURRENCY", "4")),
                                           thread_name_prefix="grading")
        self._asr = None
        self._judge = None
        self._judge_lock = threading.Lock()
        self.state = "starting"          # starting | warming | ready | error
        self.current: tuple[str, int] | None = None
        self.load_error: str | None = None
        self.grading_now = 0

    # ------------------------------------------------------------ public

    def start(self) -> None:
        for job in store.pending_answers(("queued", "processing")):
            self._q.put(job)
        for test_id, index in store.pending_answers(("grading",)):
            self.submit_grading(test_id, index)
        self._thread.start()

    def submit(self, test_id: str, index: int) -> None:
        store.set_status(test_id, index, "queued")
        self._q.put((test_id, index))

    def submit_grading(self, test_id: str, index: int) -> None:
        store.set_status(test_id, index, "grading")
        self._grading.submit(self._grade, test_id, index)

    @property
    def queue_size(self) -> int:
        return self._q.qsize()

    # ------------------------------------------------------------ analysis (GPU)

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
                store.set_status(test_id, index, "processing", duration_s=result["verbatim"]["duration_s"])
                self.submit_grading(test_id, index)
            except Exception as e:  # noqa: BLE001
                log.error("analysis failed for %s/%s\n%s", test_id, index, traceback.format_exc())
                store.set_status(test_id, index, "error", error=f"{type(e).__name__}: {e}")
            finally:
                self.current = None
                self._q.task_done()

    # ------------------------------------------------------------ grading (network)

    def _get_judge(self):
        from speaking.judge import get_judge

        with self._judge_lock:
            if self._judge is None:
                self._judge = get_judge()
            return self._judge

    def _grade(self, test_id: str, index: int) -> None:
        from speaking.judge.grader import grade_answer

        self.grading_now += 1
        try:
            analysis = store.load_result(test_id, index)
            if analysis is None:
                raise RuntimeError("no analysis to grade")
            item = store.load_test(test_id).items[index]
            grading = grade_answer(item.model_dump(), analysis, self._get_judge())
        except Exception as e:  # noqa: BLE001
            log.error("grading failed for %s/%s\n%s", test_id, index, traceback.format_exc())
            grading = {"status": "error", "message": f"{type(e).__name__}: {e}"}
        finally:
            self.grading_now -= 1
        store.save_grading(test_id, index, grading)
        store.set_status(test_id, index, "done")


worker = AnalysisWorker()
