"""REST API under /api."""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from . import content, store
from .config import EXAMINER_AUDIO
from .schemas import BankQuestion, CreateTest, TestDetail, TestSummary
from .worker import worker

router = APIRouter(prefix="/api")

# Audio is served as application/octet-stream on extension-less URLs: download managers (IDM)
# intercept audio/* responses and *.wav URLs. The UI fetches bytes and plays them from a blob.
_OCTET = "application/octet-stream"


def _test_or_404(test_id: str):
    try:
        return store.load_test(test_id)
    except KeyError:
        raise HTTPException(404, f"test {test_id} not found") from None


@router.get("/health")
def health() -> dict:
    return {"ok": True, "worker": worker.state, "queue": worker.queue_size,
            "current": worker.current, "grading": worker.grading_now, "error": worker.load_error}


@router.get("/questions", response_model=list[BankQuestion])
def questions():
    return content.list_questions()


@router.get("/audio/{clip_id}")
def examiner_audio(clip_id: str):
    p = (EXAMINER_AUDIO / f"{clip_id}.wav").resolve()
    if p.parent != EXAMINER_AUDIO.resolve() or not p.exists():
        raise HTTPException(404, "no such clip")
    return FileResponse(p, media_type=_OCTET, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/tests", response_model=list[TestSummary])
def tests():
    return store.list_tests()


@router.post("/tests", response_model=TestDetail)
def create_test(body: CreateTest):
    if body.mode == "single":
        if not body.question_id:
            raise HTTPException(400, "question_id is required for single mode")
        try:
            t = content.assemble_single(body.question_id)
        except KeyError:
            raise HTTPException(404, f"question {body.question_id} not found") from None
    else:
        t = content.assemble_full()
    store.save_test(t)
    return store.detail(t.id)


@router.get("/tests/{test_id}", response_model=TestDetail)
def get_test(test_id: str):
    _test_or_404(test_id)
    return store.detail(test_id)


@router.post("/tests/{test_id}/answers/{index}")
async def upload_answer(test_id: str, index: int, audio: UploadFile = File(...)):
    t = _test_or_404(test_id)
    if not 0 <= index < len(t.items):
        raise HTTPException(404, "no such question in this test")
    data = await audio.read()
    try:
        store.save_upload(test_id, index, data, audio.filename or "answer.webm")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except Exception as e:  # noqa: BLE001  (undecodable audio etc.)
        raise HTTPException(400, f"could not read audio: {e}") from None
    worker.submit(test_id, index)
    return store.get_status(test_id, index)


@router.get("/tests/{test_id}/answers/{index}")
def get_answer(test_id: str, index: int):
    _test_or_404(test_id)
    st = store.get_status(test_id, index)
    ready = st.status in ("grading", "done")
    return {"state": st,
            "result": store.load_result(test_id, index) if ready else None,
            "grading": store.load_grading(test_id, index) if st.status == "done" else None}


@router.post("/tests/{test_id}/answers/{index}/regrade")
def regrade(test_id: str, index: int):
    _test_or_404(test_id)
    if store.load_result(test_id, index) is None:
        raise HTTPException(404, "this answer has not been analysed yet")
    (store.answer_dir(test_id, index) / "grading.json").unlink(missing_ok=True)
    worker.submit_grading(test_id, index)
    return store.get_status(test_id, index)


@router.post("/tests/{test_id}/answers/{index}/bangla")
def bangla(test_id: str, index: int):
    """Bangla summary of the feedback, made on first request and stored in grading.json."""
    from speaking.judge import JudgeError, get_judge
    from speaking.judge.grader import bangla_summary

    _test_or_404(test_id)
    g = store.load_grading(test_id, index)
    if not g or not g.get("feedback"):
        raise HTTPException(404, "this answer has no feedback yet")
    fb = g["feedback"]
    if not fb.get("bangla_summary"):
        try:
            fb["bangla_summary"] = bangla_summary(fb, get_judge())
        except JudgeError as e:
            raise HTTPException(502, f"could not make the Bangla summary: {e}") from e
        store.save_grading(test_id, index, g)
    return {"bangla_summary": fb["bangla_summary"]}


@router.post("/tests/{test_id}/answers/{index}/reanalyze")
def reanalyze(test_id: str, index: int):
    _test_or_404(test_id)
    if not (store.answer_dir(test_id, index) / "audio.wav").exists():
        raise HTTPException(404, "no recording for this question")
    worker.submit(test_id, index)
    return store.get_status(test_id, index)


@router.get("/tests/{test_id}/answers/{index}/audio")
def answer_audio(test_id: str, index: int):
    _test_or_404(test_id)
    p = store.answer_dir(test_id, index) / "audio.wav"
    if not p.exists():
        raise HTTPException(404, "no recording")
    return Response(p.read_bytes(), media_type=_OCTET)
