# IELTS Speaking practice (local MVP)

Record answers to IELTS-style questions, get a verbatim transcript (fillers, repetitions, pauses)
and fluency measurements. Band estimates (LLM judge) and pronunciation come next. See
[docs/PLAN.md](docs/PLAN.md).

## Layout

```
backend/     FastAPI: /api routes, background analysis worker, serves the built UI
frontend/    Vite + React 19 (React Compiler) + Tailwind 4
speaking/    the speech pipeline library (ASR, VAD, fluency, judge client)
content/     question bank + pre-rendered examiner audio
tools/       CLI helpers (render TTS, transcribe a file, check judge, re-run sessions)
tests/       pytest
data/        local recordings (gitignored)
```

Heavy files live on `Z:\ielts-audio\` (Python environment, models, caches); `.venv` is a junction to it.

## Run

```powershell
# one-time UI build, then a single server for UI + API on http://127.0.0.1:8000
cd frontend; pnpm install; pnpm build; cd ..
.venv\Scripts\python -m backend
```

Frontend development with hot reload (Vite on :5173 proxies /api to :8000):

```powershell
.venv\Scripts\python -m backend      # terminal 1
cd frontend; pnpm dev                # terminal 2 -> http://localhost:5173
```

## Useful commands

```powershell
.venv\Scripts\python -m pytest -q tests                      # unit tests
.venv\Scripts\python tools\transcribe.py some.wav            # transcribe a file
.venv\Scripts\python tools\render_tts.py                     # re-render examiner audio after editing questions
.venv\Scripts\python tools\check_judge.py                    # test the Gemini/OpenRouter judge config
```

Config lives in `.env` (gitignored): `GEMINI_API_KEY`, `JUDGE_PROVIDER`, `JUDGE_MODEL`, optional
`ASR_BACKEND` (crisper|whisper), `ASR_MODEL`, `IELTS_MODELS_DIR`.
