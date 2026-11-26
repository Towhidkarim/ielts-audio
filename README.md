# IELTS Speaking practice (local MVP)

Record answers to IELTS-style questions, get a verbatim transcript (fillers, repetitions, pauses),
fluency measurements, and experimental band estimates with feedback for Fluency & Coherence, Lexical
Resource and Grammar (LLM judge). Pronunciation comes next.

Docs: [plan](docs/PLAN.md) · [speech-to-text](docs/ASR.md) · [grading, cost and calibration](docs/GRADING.md)

## Layout

```
backend/     FastAPI: /api routes, background analysis worker, serves the built UI
frontend/    Vite + React 19 (React Compiler) + Tailwind 4
speaking/    the speech pipeline library (ASR, VAD, fluency, judge client, grader, scoring)
prompts/     judge instructions, band descriptors, example answers, output schemas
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
.venv\Scripts\python tools\check_judge.py                    # test the judge config
.venv\Scripts\python tools\check_openrouter.py                # check the OpenRouter key and models
.venv\Scripts\python tools\compare_asr.py [test_id]           # Scribe vs stored CrisperWhisper results
```

Config lives in `.env` (gitignored):

- `OPENROUTER_API_KEY`: used for both transcription and grading by default.
- `ASR_BACKEND`: `scribe` (default, ElevenLabs Scribe v2 via OpenRouter; the audio leaves the machine),
  `crisper` or `whisper` (local GPU). `ASR_MODEL` overrides the model.
- Judge: `JUDGE_PROVIDER` (`openrouter` default, or `gemini` with `GEMINI_API_KEY`), `JUDGE_MODEL`
  (default `anthropic/claude-haiku-5.5`), `JUDGE_FALLBACK_MODEL`, `JUDGE_SAMPLES`, `JUDGE_REASONING`,
  `JUDGE_PROVIDER_SORT`, `JUDGE_CONCURRENCY`. See [docs/GRADING.md](docs/GRADING.md).
- `IELTS_MODELS_DIR`: where local models and caches live (default `Z:\ielts-audio\models`).
