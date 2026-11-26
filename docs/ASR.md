# Speech-to-text: how it works and why

Status: 2026-11-26. Code: `speaking/asr/`. Backend chosen with `ASR_BACKEND` in `.env`.

Every backend returns the same `Transcript` (words with start/end time, confidence and a kind:
`word`, `filler`, `event`, `cutoff`), so fluency, grading and the UI never depend on which model ran.

| `ASR_BACKEND` | Model | Runs | Notes |
|---|---|---|---|
| `scribe` (default) | ElevenLabs Scribe v2 via OpenRouter | cloud, ~1-2 s per answer | best word accuracy on accented speech; audio leaves the machine |
| `crisper` | CrisperWhisper 2.0 turbo (CTranslate2, own decode loop) | local GPU, ~2 s per answer | verbatim model; best at false starts |
| `whisper` | Whisper large-v3-turbo (faster-whisper) | local GPU | baseline only; drops false starts |

## What the pipeline needs from ASR

Fluency is measured from the transcript, so the transcript must be **verbatim**: keep "um"/"uh",
repetitions ("I I think"), cut-off words ("th-"), and grammar mistakes exactly as spoken. Most ASR
models are trained to clean these up, which would hide exactly what we measure. Word timings must be
good enough to find pauses of 0.25 s and more; Silero VAD then corrects word edges that sit in silence
(`fluency.snap_to_vad`).

## Scribe v2 through OpenRouter (default)

`speaking/asr/scribe.py`

- One request per answer to `POST https://openrouter.ai/api/v1/audio/transcriptions` with
  `model: elevenlabs/scribe-v2`, base64 WAV, `language: en`, `response_format: verbose_json`,
  `timestamp_granularities: ["word"]`. Uses the same `OPENROUTER_API_KEY` as the judge; no ElevenLabs key.
- The response has `words[] = {word, start, end, confidence}`. Confidence is used like CrisperWhisper's
  word probability (words below 0.5 are shown to the judge as `[?word]`).
- Scribe v3 is the newer model but was not on OpenRouter at the time; switch with `ASR_MODEL` when it is.
- OpenRouter does not pass Scribe's `no_verbatim` switch, so Scribe's default (verbatim) is what we
  get. The clean "without the hesitations" text is made locally from the verbatim words (drop fillers,
  sound events, cut-offs and an immediately repeated word), so one request serves both views.
- Post-processing: sound events in round brackets become `[event]`; a false start glued to the next
  word ("pla-place") is split into a cut-off and the word. Real hyphenated words ("well-known") are kept
  because their first part is not the start of the second. Tests: `tests/test_scribe.py`.
- Retries twice on network errors and 5xx; 4xx fails fast.
- Price: about $0.00006-0.00007 per second of audio (silence included), about $0.04 per 10 minutes.

### Scribe vs CrisperWhisper on our recordings

`tools/compare_asr.py` re-runs saved answers through Scribe and prints both transcripts and the
fluency numbers side by side (outputs go to `data/compare/`, gitignored). On 18 real answers (one
full mock test plus two single answers, ~4 minutes of speech):

| | CrisperWhisper | Scribe v2 |
|---|---|---|
| Words | 620 | 620 |
| Fillers | 5 | 4-5 (varies between runs) |
| Cut-off words | 8 | 4 before the split fix, 6 after |
| Mid-sentence pauses | 30-33 | 24-27 (adds more punctuation, so more pauses count as sentence boundaries) |
| Pauses over 1 s | 5 | 5 |
| Bangladeshi place names, content words | several mistakes | correct |

Scribe fixed real word errors that changed the meaning of an answer, and a misheard content word
dragged one answer's grade down by about half a band. Word timings and the derived fluency numbers
were close (longest fluent run within ~0.1-0.5 s). Scribe sometimes writes a false start as a full
word ("th- th- the" becomes "the, the") or drops it. Its output can differ slightly between runs.

## CrisperWhisper on Windows (local option)

`speaking/asr/crisper.py`. The `crisperwhisper` package could not be used as shipped: its fast engine
needs a Linux-only CTranslate2 fork, and its PyTorch path gives NaNs in float16 on a GTX 16xx and runs
out of memory in float32. What we do instead:

1. Convert the checkpoint once to CTranslate2 (`Z:\ielts-audio\models\crisperwhisper\`) and rewrite its
   `config.json` to the CTranslate2 layout with CrisperWhisper's alignment heads.
2. Decode with our own loop on upstream CTranslate2 (int8_float16, greedy): the mode tokens
   `[verbatim_1..5]` or `[intended_1..5]` go before the start sequence; filler and sound tokens
   (`[UM]`, `[UH]`, `[laughter]` ...) are kept as their own words (faster-whisper's decoder drops them).
3. Time words with `align()` (pass the mel frame count, not half of it), then split into ≤29 s chunks
   at VAD boundaries.

The pip NVIDIA DLLs are registered with `os.add_dll_directory` in `speaking/paths.py`.
