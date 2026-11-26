from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

# queued -> processing (ASR + fluency, GPU) -> grading (LLM judge) -> done; error if ASR fails.
# A grading failure still ends in "done", with the error recorded in grading.json.
AnswerStatus = Literal["missing", "queued", "processing", "grading", "done", "error"]


class CueCard(BaseModel):
    prompt: str
    bullets: list[str]
    final: str


class TestItem(BaseModel):
    index: int
    question_id: str
    part: int
    topic: str
    text: str
    kind: Literal["question", "cue_card"] = "question"
    cue_card: CueCard | None = None
    pre: list[str] = []           # examiner clip ids played before the question audio
    prep_s: int = 0               # Part 2 preparation time
    max_s: int = 40               # recording cap


class Test(BaseModel):
    id: str
    mode: Literal["full", "single"]
    created: str
    items: list[TestItem]
    outro: list[str] = []         # examiner clip ids played after the last answer


class AnswerState(BaseModel):
    index: int
    status: AnswerStatus
    error: str | None = None
    duration_s: float | None = None
    updated: str | None = None


class TestDetail(BaseModel):
    test: Test
    answers: list[AnswerState]


class TestSummary(BaseModel):
    id: str
    mode: str
    created: str
    n_items: int
    n_done: int
    title: str


class CreateTest(BaseModel):
    mode: Literal["full", "single"] = "full"
    question_id: str | None = None


class BankQuestion(BaseModel):
    id: str
    part: int
    topic: str
    text: str
