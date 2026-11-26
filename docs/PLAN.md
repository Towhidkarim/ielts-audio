# IELTS Speaking Assessment: Offline MVP Plan

Status: draft v3 (2026-11-26). Builds on `IELTS_SPEAKING_MVP.md` (reference, not spec). Where this plan disagrees with it, the reason is given.

Machine: Windows 10, Python 3.11, 16 GB RAM, GTX 1650 (4 GB VRAM, Turing). ffmpeg is not installed yet.

### Changes in v3 (2026-11-26)

- **Speech-to-text default is now ElevenLabs Scribe v2 via OpenRouter** (cloud). CrisperWhisper stays as
  the local option (`ASR_BACKEND=crisper`). Details and the comparison: [ASR.md](ASR.md).
- **Judge is Claude Haiku 5.5 via OpenRouter** (team decision), with Sonnet 5.5 as fallback. Gemini 4
  Hydrogen was the first judge and is still selectable.
- Grading is built (Phase 4 in progress): one full-feedback request plus two band-only checks, thinking
  off, prompt caching, Bangla on demand; ~6-9 s and ~$0.001 per answer. Calibration against stronger
  models led to prompt changes. Details: [GRADING.md](GRADING.md).
- The transcript (and with Scribe, the audio) now leaves the machine; this replaces "audio stays local".

### Changes in v2

- Speech-to-text default is now **CrisperWhisper 2.0 turbo** (verbatim, keeps fillers, tighter timestamps), with Whisper large-v3-turbo as the baseline.
- The separate character-level "what was heard" model is dropped. The phoneme model covers that job, so the stack is two local models.
- **No teachers in the MVP.** Validation uses public scored data, published examiner-rated samples, consistency checks and controlled-degradation tests (section 3). Teacher calibration moves to a later phase.
- **Audio stays local** for the MVP, but the judge interface keeps an optional audio-input path open.
- The top line in the reference word view is an **improved version** of the learner's answer. The UI spec is updated to match (section 2.8).

---

## 0. Decisions that differ from the reference notes

| Topic | Reference notes | This plan | Why |
|---|---|---|---|
| Speech-to-text | faster-whisper small/medium/large-v3 | **CrisperWhisper 2.0 turbo**, with Whisper large-v3-turbo as baseline | Standard Whisper drops fillers, smooths false starts and quietly fixes grammar, which is exactly what we need to measure. CrisperWhisper is trained to transcribe verbatim. |
| Unit of scoring | Band per answer | **Feedback per answer, bands per part and per test** | IELTS rates the whole test holistically. A one-sentence Part 1 answer is too little evidence for a band, which is how the screenshot ended up with a harsh 4.0. Per-answer cards keep their evidence and fixes, but each card shows "not enough speech for a band" when an answer falls below the evidence threshold. |
| Word confidence | Whisper word probability | **A fused score**: ASR word probability plus phoneme goodness (GOP) | ASR probabilities are poorly calibrated, and an ASR's built-in language model can write the intended word even when the audio was unclear. |
| "at vs in the morning" | Check confidence | **Compare competing hypotheses**: score the audio segment against both word sequences with forced alignment and keep the one that fits better | This settles "grammar slip or ASR mishearing" with evidence instead of a guess. |
| Pause detection | Gaps between Whisper words | **Silero VAD plus word timestamps** | Even good word timestamps drift; VAD gives the true silence boundaries at the 0.25 s pause threshold. |
| Pronunciation band | Rules | Rules on **validated** features. The band is computed in code and the LLM only phrases the feedback. | Stops the LLM from inventing pronunciation claims it cannot hear. |
| LLM temperature 0 | Yes | Not available on Claude Haiku 5.5 (non-default sampling values return a 400). Run **N=3 calls and take the median**, with a schema-validated output. | Consistency comes from aggregating calls, not from a sampling flag. |
| "Task Response" card | Present in the screenshot | Dropped. Answer development becomes part of Fluency & Coherence, and a **Pronunciation** card is added. | Matches the four official Speaking criteria. |
| Calibration | Teacher-scored recordings | **Deferred.** MVP uses public scored data and synthetic checks. | No teachers available for the MVP. |

---

## 1. Architecture

Build a pure Python library with a single entry point. The Gradio UI and the later production server are thin clients of it.

```
assess_answer(audio, question_ctx)  -> AnswerReport   (per-answer evidence + feedback)
assess_part(answers)                -> PartReport     (bands for the part)
assess_test(parts)                  -> TestReport     (overall band range)
```

```
                ┌─ ASR: CrisperWhisper 2.0 turbo ─────── words, fillers, timestamps, prob
audio.wav ──VAD─┤
                └─ Phoneme model: wav2vec2 espeak CTC ── phone posteriors
                         │
     align / GOP / hypothesis check ─► word table (said, clarity, flags)
                         │
     fluency features ◄──┤──► pronunciation features (GOP, substitutions, prosody)
                         │
     LLM judge (transcript + markers + numbers + descriptors + anchors), N=3 median
                         │
     scoring.py: rules now, calibrated model later ─► bands as ranges + evidence
```

Each box sits behind its own small interface (`ASR`, `PhonemeScorer`, `Judge`, `TTS`), so models can be swapped and A/B-tested by the eval harness.

### 1.1 Proposed layout

```
speaking/                 # the library (no UI imports)
  pipeline.py             # analyze_answer(): ASR -> VAD -> fluency (-> judge, pronunciation next)
  audio.py                # load audio, Silero VAD
  asr/crisper.py  asr/whisper.py
  align.py                # (next) forced alignment, GOP, hypothesis comparison
  features/fluency.py     # features/pronunciation.py, prosody.py next
  judge/base.py  judge/openrouter.py  judge/gemini.py
  scoring.py              # (next)
prompts/                  # (next) judge system prompt, schema, band descriptors, anchors
content/questions.json  content/audio/
backend/                  # FastAPI: routes, test assembly, file store, single GPU worker queue
frontend/                 # Vite + React 19 (React Compiler) + Tailwind 4: home, exam runner, results
eval/                     # datasets, runners, metrics, HTML reports
tests/                    # unit tests (fluency math on synthetic timestamps, alignment)
data/tests/<id>/answers/<n>/   # upload.webm, audio.wav, status.json, result.json
```

**UI decision (2026-11-26):** Gradio was replaced by a Vite/React app served by the FastAPI backend (one port in normal use; Vite dev server proxies `/api` during UI work). The API is the first version of the production API server. Audio is served as `application/octet-stream` on extension-less URLs and played from blob URLs, because download managers (IDM) intercept audio URLs.

---

## 2. Components

### 2.1 Speech-to-text: words, fillers and timestamps

- **Update (v3): the default is now Scribe v2 via OpenRouter; see [ASR.md](ASR.md). CrisperWhisper below is the local option.**
- **Local option: CrisperWhisper 2.0 turbo** (~809M parameters, ~1.6 GB download, ~1.5-2.5 GB VRAM). It is trained to keep fillers ("um", "uh"), repetitions and false starts, not to correct grammar, and to give tighter word timestamps (its makers claim ~30-40 ms error; unverified).
- **Baseline: Whisper large-v3-turbo** in faster-whisper, int8 (~1.5-2 GB VRAM). Settings: `word_timestamps=True`, `vad_filter=True`, `condition_on_previous_text=False`, `beam_size=5`, and an `initial_prompt` full of fillers.
- **First checks (Phase 1):**
  1. Whether it converts to faster-whisper (CTranslate2) format. If not, run it through Hugging Face transformers. That is slower but acceptable because analysis runs in the background (2.7).
  2. Its maker's claims on our own recordings: filler recall, false-correction count, accented-speech accuracy, timestamp error.
- Licence review is out of scope for the MVP (team decision, 2026-11-26).
- **How it runs (2026-11-26, `speaking/asr/crisper.py`).** The `crisperwhisper` package could not be used directly on this machine: its fast engine needs a Linux-only CTranslate2 fork, and its PyTorch path produces NaNs in float16 (a GTX 16xx issue) and runs out of memory in float32. Instead the checkpoint is converted once to CTranslate2 (`Z:\ielts-audio\models\crisperwhisper\`), its `config.json` rewritten to the CTranslate2 layout with CrisperWhisper's supervised alignment heads, and decoded by our own loop on upstream CTranslate2 (int8_float16, greedy): mode tokens `[verbatim_1..5]` / `[intended_1..5]` before the start sequence, fillers and sounds kept as their own tokens (`[UM]`, `[UH]`, `[laughter]`, `[breath]` ...), words timed with `align()`. faster-whisper itself drops those tokens, so it is used only for audio decoding, VAD and features.
- **First results** (synthetic disfluent TTS clip, 8 s): fillers, repetition ("I I mean") and the grammar error ("at the morning") all kept, intended mode gives the clean version, ~2 s per clip, no invented trailing words. Whisper turbo with a filler prompt kept the fillers but dropped the false start. Real recordings still decide.
- Others (Parakeet TDT 0.6B, Nemotron Transcribe, Qwen3-ASR) are tested only if CrisperWhisper disappoints. LLM-decoder ASRs (Qwen3-ASR, Granite, Canary-Qwen) top the accuracy leaderboards but are more likely to "fix" what the learner said. Do not use distil-whisper; it drops disfluencies even more.

### 2.2 Phonemes and pronunciation

- **First task of Phase 3 (noted 2026-11-26):** test CrisperWhisper's built-in forced aligner (`timing_method="forced_aligner"`, package extra `nyra-forced-aligner`, English only). It returns phones per word with timings and a per-word timing confidence. If those phones and confidences are usable for sound-level scoring on our recordings, it may replace or shrink the wav2vec2 step below; if not, wav2vec2 stays the plan. Check that it runs on Windows / the GTX 1650 (the package's PyTorch path had float16/memory problems, see 2.1).
- Phoneme model: `facebook/wav2vec2-lv-60-espeak-cv-ft` (English-trained; the multilingual xlsr-53 variant is the fallback). It outputs speech sounds written in IPA (e.g. /θ/ in "think"), not words. Nothing else in the pipeline sees pronunciation at the sound level.
- Canonical phones come from **espeak-ng** via `phonemizer`, with CMUdict as a cross-check.
- **GOP (goodness of pronunciation)**: CTC forced alignment of the canonical phones (`torchaudio.functional.forced_align`) gives each phone a posterior-based score. This beats "free decode then diff" because it measures how well the audio fits each expected phone.
- **Substitution patterns**: free phone decoding aligned to the canonical phones yields counts such as `/θ/→/t/ ×6 (think, three, thing)`. These feed the drill list. Count a pattern only when it recurs, never for a single instance.
- **"What was heard"**: words whose sounds score poorly are flagged as unclear, and the heard pronunciation is rendered from the decoded phones. This replaces the separate character-level ASR from v1. If testing shows unclear words slip through (the ASR writes the intended word and the phones still fit it), add back a no-language-model character ASR (e.g. `facebook/wav2vec2-large-960h-lv60-self`, ~0.7 GB).
- **Prosody** (Parselmouth): pitch range and standard deviation in semitones (monotone flag), speech/pause rhythm, and nPVI on vowel durations from the alignment (syllable-timed vs stress-timed). Treat these as indicative, not scored heavily.
- **Guardrail**: words with low fused confidence are marked "uncertain" and are not penalized as pronunciation errors.
- **Learner-facing labels**: never show raw IPA by default. Show *"th" as in think* with example words, with IPA in small print for advanced users.
- **Validation**: speechocean762 (5k non-native utterances with expert phone/word/sentence scores, CC BY 4.0). Target: our word/sentence-level scores correlate with the human ones at a level comparable to published GOP baselines. L2-ARCTIC (includes Hindi L1 speakers; research use only) checks the substitution detector. Our own Bangladeshi recordings then check that it transfers.

### 2.3 Hypothesis check (the "at/in the morning" problem)

For each flagged span, build the alternatives (the ASR word, the phone-decoded word, and for prepositions or articles the common confusion set), force-align each against the audio segment, and compare the acoustic scores.

- The audio clearly supports "in": an ASR glitch. Nothing is penalized.
- The audio clearly supports "at": a real **grammar** error (preposition), sent to the judge typed as grammar, not lexis.
- Neither fits clearly: the word is shown as "unclear", the judge is told it is uncertain, and it gets a pronunciation or intelligibility note only.

### 2.4 Fluency features

These come from the VAD segments plus word timestamps: speech rate, articulation rate, pause count and mean, long pauses (>1 s), **mid-clause vs boundary pauses** (clause boundaries from punctuation plus a small spaCy parse), longest fluent run, filler rate, repetitions, self-corrections, and answer length in words and seconds. The thresholds live in a config file. Unit tests use synthetic timestamp data.

### 2.5 LLM judge

**As built (v3): see [GRADING.md](GRADING.md).** Haiku 5.5 via OpenRouter; 1 full-feedback request + 2 band-only checks per answer (median of 3); per-answer grading only, part-level grading not built yet. The original design follows.


- Interface `Judge.grade(payload) -> JudgeResult` (pydantic, strict schema), with two adapters:
  - **OpenRouter** (company key), covering:
    - **Claude Haiku 5.5** (`claude-haiku-5-5`, $0.10 / $0.50 per MTok), the primary candidate.
    - Gemini models available on the key, as the comparison arm.
    - **Claude Sonnet 5.5** as a quality reference during evaluation only, to tell whether Haiku's misses come from the model or from the prompt.
  - **Gemini direct**, using a personal Gemini key if OpenRouter's Gemini access is limited.
- Verify per model that the route supports structured or JSON output. If it does not, fall back to tool-call or JSON-mode plus validate-and-retry.
- **Input**: part and question; a transcript annotated with markers (`I usually eat (um) [pause 1.2s] bread at the morning, of course.`, uncertain words tagged `[?word]`); fluency numbers; the hypothesis-check outcomes; the public IELTS Speaking band descriptors; 2-3 anchor answers per band.
- **Output per criterion**: band, evidence (exact quotes), errors `{quote, fix, type}`, a short Bangla explanation (generated behind the toggle). Per answer, also an **improved version** of the learner's answer (2.8).
- **The LLM scores** Lexical Resource, Grammatical Range & Accuracy, and the *coherence/development* half of Fluency & Coherence. It never scores pronunciation or raw fluency, but it explains them from the numbers it is given.
- **Consistency**: 3 calls, take the median band, and report the spread. A spread above 1 band triggers a fourth call and a log entry.
- **Granularity**: one call per answer for feedback, plus one call per part over the full part transcript for the part-level bands.
- **Cost**: roughly 4-6K input tokens (descriptors and anchors, cacheable) and 1K output per call. On Haiku 5.5 that is about $0.001 per call, so well under $0.05 for a full test even with ×3 sampling.
- **Audio path (kept open, off for the MVP)**: the payload type allows an optional audio attachment, so an audio-capable judge (e.g. Gemini with audio input) can be added as an evaluation arm later without changing callers. For the MVP only transcripts and numbers leave the machine.

### 2.6 Scoring

**As built (v3):** `speaking/scoring.py`. The judge's band leads; the fluency rule can only lower Fluency & Coherence by half a band. See [GRADING.md](GRADING.md).


- Stage A (rules): Fluency & Coherence = blend(rule band from fluency features, LLM coherence band). Pronunciation = rule band from GOP, intelligibility and prosody. Lexical Resource and Grammatical Range & Accuracy come from the LLM.
- Report **ranges** (e.g. 5.0-5.5) whose width comes from judge spread and the amount of evidence. Label everything **experimental**.
- Evidence gating: an answer under about 15 words or 8 s of speech gets feedback but no band.
- Stage B (calibrated, post-MVP): once teacher-scored data exists, fit a small regression or gradient-boosting model mapping (features + LLM bands) to teacher bands, per criterion.

### 2.7 TTS and exam flow

- **Kokoro-82M** (Apache-2.0), voice `af_heart` (American female, chosen by listening comparison 2026-11-26), speed 1.0, pre-rendered once into `content/audio/`. Local only, no cloud TTS. If more natural speech is needed later, try a larger local model such as Chatterbox.
- Flow: Part 1 (4-5 questions, ~30 s cap) → Part 2 (cue card, 60 s prep, ≤2 min, early finish) → Part 3 (3-4 linked questions). Controls: repeat question, "I'm done", generous silence timeout, optional subtitles.
- **Pipelining**: analysis of answer *k* runs in a background worker while question *k+1* plays, and results appear at the end as in a real test. This hides most of the latency on the 1650.

### 2.8 Results view (per question)

The reference app's top line is an **improved version** of the learner's answer, with the learner's heard words and per-word confidence underneath. We keep that idea and separate three things the reference mixed together:

1. **What you said**: the verbatim transcript with fillers and pauses shown, each word coloured by **clarity** (fused confidence: green / amber / red). Unclear words get a tooltip with the expected vs heard sound.
2. **Corrections**: grammar and word-choice errors marked inline on that transcript (e.g. ~~at~~ → in, typed as grammar), only when the hypothesis check confirms the word was really said.
3. **Improved version**: the LLM's upgraded answer, close to the learner's own content, with the changes highlighted so the learner can see what changed and why.

Below that: the four criterion cards (band range, evidence quotes, one "try:" example), the fluency stats panel, the pronunciation drill list, and the Bangla toggle. Part and test bands appear on a summary page.

### 2.9 VRAM and latency budget (GTX 1650)

| Model | VRAM (approx.) | Time for a 30 s answer (rough guess, to be measured) |
|---|---|---|
| CrisperWhisper 2.0 turbo | 1.5-2.5 GB | 3-10 s (depends on faster-whisper conversion) |
| wav2vec2 phoneme (fp16) | ~0.7 GB | <1 s |
| LLM judge ×3 (parallel, remote) | n/a | 2-5 s |

Both local models stay resident at about 3 GB in total. If memory gets tight, the phoneme model runs on the CPU. Part 2 answers (2 min) take about 4× longer, which is acceptable because of pipelining.

---

## 3. Evaluation without teachers ("quality first")

Every component is gated by a measured number before the next phase starts. `eval/run.py <suite>` writes a JSON and HTML report so model, prompt or threshold changes can be compared. Without teachers, band accuracy cannot be proven in the MVP, so the strategy is to validate each component against what ground truth does exist and to check that scores move in the right direction.

| Suite | Data | Metrics | Gate (initial, revisit) |
|---|---|---|---|
| ASR bake-off | 30-50 own clips (hesitant, Bangladeshi-accented, various levels) with hand-made **verbatim** transcripts | WER, **filler recall**, **false-correction count** (grammar silently fixed), timestamp error, latency, VRAM | Filler recall ≥ 80%, false corrections near 0 |
| Pronunciation | speechocean762 test split; L2-ARCTIC subset; own clips | Pearson r vs human word/sentence scores; substitution precision/recall | Comparable to published GOP baselines |
| Hypothesis check | 20+ crafted clips (say "at" vs "in", "a" vs "the" deliberately) | Accuracy of the call | ≥ 90% on clear speech |
| Judge consistency | 30 transcripts × 5 runs per model | Band std, % runs identical | std ≤ 0.25 band after median-of-3 |
| Judge validity | Published examiner-rated sample answers (official IELTS sample tests and practice books; internal use only), transcribed | MAE, % within 0.5 band, per criterion | Clearly beat a "predict the mean" baseline |
| Controlled degradation | Good answers (own recordings or TTS) with injected problems: added fillers and long pauses, swapped prepositions and tenses, simplified vocabulary, shortened answers | Each injected problem lowers the matching criterion and leaves the others roughly unchanged | Correct direction in ≥ 90% of pairs |
| Cross-model agreement | Same transcripts through Haiku 5.5, Gemini and Sonnet 5.5 | Band disagreement per criterion | Large disagreements reviewed by hand |
| End-to-end (post-MVP) | 40-50+ full tests scored by 1-2 IELTS teachers | % within 0.5 band per criterion, bias across L1/level; inter-teacher agreement as ceiling | Target ≥ 70% within 0.5 |

Also needed: a **consent form** and retention rule for every recording collected, even from friends and colleagues.

---

## 4. Phases (each ends when its gate passes, not on a date)

0. **Setup and data kit**: install ffmpeg, espeak-ng, CUDA 12 runtime wheels, and the models; benchmark VRAM and speed on the 1650; create the repo skeleton and pydantic report schema; download speechocean762; write the band descriptors and anchors into `prompts/`; collect and transcribe the published sample answers; record the first 20 test clips (including the at/in case) with verbatim transcripts.
1. **ASR check**: CrisperWhisper 2.0 turbo vs Whisper large-v3-turbo on our clips, including the faster-whisper conversion. Lock the default.
2. **Fluency**: VAD plus the features, unit tests on synthetic timestamps, and a CLI that prints the stats for a WAV.
3. **Alignment and pronunciation**: GOP, substitutions, prosody, fused word confidence, "what was heard", and the hypothesis check. Validate on speechocean762 and the crafted clips.
4. **Judge**: prompts, schema, both adapters, the consistency, validity, degradation and cross-model suites, and the Haiku vs Gemini vs Sonnet comparison. Pick the default model.
5. **Scoring, exam flow and UI**: Gradio with the results view in 2.8, part and test bands, the Bangla toggle, and Kokoro audio pre-rendered.
6. **Teacher calibration (post-MVP)**: teacher-scored data, fit Stage B, re-run all suites.
7. **Production prep**: wrap the library in a job API (FastAPI plus a queue, GPU worker such as T4 or L4), a licence review, decide on the audio-to-cloud path, and a load test.

---

## 5. Storage and production packaging

**Local MVP (disk layout).** S: (SSD) is nearly full, so it holds only code, content and session data. Everything heavy lives on Z:\ielts-audio\:

- `venv\`: the Python environment. `S:\...\ielts-audio\.venv` is a directory junction pointing to it.
- `models\`: Hugging Face cache, torch cache, pip cache, local wheels (set by `IELTS_MODELS_DIR`, default `Z:\ielts-audio\models`, applied by `speaking/paths.py`).

Nothing goes on C:.

**Production.** PyTorch and the Hugging Face stack are development tools here. The production worker should not carry them:

- Split into an **API server** (users, sessions, exam flow, judge calls; no ML libraries) and a **GPU worker** (audio in, features out).
- Worker runtimes: speech-to-text via **CTranslate2** (faster-whisper engine; convert the chosen checkpoint once), the phoneme model exported to **ONNX** and run with ONNX Runtime GPU. Expected image size is about 2-3 GB including NVIDIA libraries, versus 6-8 GB with PyTorch.
- Kokoro is not deployed: question audio is pre-rendered and served as static files. New questions are rendered offline, or with the small ONNX Kokoro build if on-demand TTS is ever needed.
- Model weights live in object storage or a persistent volume and are loaded at worker start, not baked into the image.
- Each model already sits behind its own interface (`ASR`, `PhonemeScorer`), so swapping the PyTorch implementation for the CTranslate2/ONNX one is a new adapter, not a rewrite.

---

## 6. Licence watch-list (before production)

- CrisperWhisper 2.0: check. Version 1 was CC BY-NC.
- espeak-ng: GPL-3. We call it as a separate binary or library, so get a legal check, or switch to a permissive G2P with an IPA mapping.
- Datasets: speechocean762 (CC BY 4.0), L2-ARCTIC (CC BY-NC 4.0, research only), IELTS sample materials (copyright, internal eval only).
- Confirm the licence of every model checkpoint at install time.

---

## 7. Resolved and open questions

Resolved (2026-11-26):

- Audio stays local for the MVP. The audio-judge path is kept open (2.5).
- The OpenRouter company key most likely covers Haiku 5.5 and some Gemini models. A personal Gemini key is available as a backup.
- No teachers for the MVP (section 3).
- The reference app's top line is an improved version of the learner's answer (2.8).

- OpenRouter key: Haiku 5.5, Sonnet 5.5, Gemini models (incl. Hydrogen and 3.8 Flash) and Scribe v2 all work with structured output (Scribe: verbose JSON with word timings).
- Judge: Haiku 5.5 (team decision, after a calibration check; see GRADING.md).

Open:

1. Validity against official examiner-scored samples (GRADING.md, "Still to do").
2. Who records the first test clips, and at which levels? Ideally a spread from beginner to strong speakers, mostly Bangladeshi.
