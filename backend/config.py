from __future__ import annotations

import os
from pathlib import Path

import speaking  # noqa: F401  (model caches -> Z:, CUDA DLLs registered)

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
QUESTIONS_FILE = CONTENT / "questions.json"
EXAMINER_AUDIO = CONTENT / "audio"
DATA = ROOT / "data"
TESTS_DIR = DATA / "tests"
FRONTEND_DIST = ROOT / "frontend" / "dist"

HOST = os.environ.get("API_HOST", "127.0.0.1")
PORT = int(os.environ.get("API_PORT", "8000"))

TESTS_DIR.mkdir(parents=True, exist_ok=True)
