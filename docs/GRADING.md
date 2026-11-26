# Grading: how it works, what it costs, how we checked it

Status: 2026-11-26. Code: `speaking/judge/` (LLM clients and grader), `speaking/scoring.py` (bands),
`prompts/` (everything the judge reads). Bands are labelled **experimental** in the UI.

## Flow per answer

1. Analysis (`speaking/pipeline.py`): transcript, VAD, fluency numbers. See [ASR.md](ASR.md).
2. Grading (`speaking/judge/grader.py`), in a separate thread pool after analysis:
   - The judge gets the part and question, the **annotated verbatim transcript** (fillers, `(pause 1.2s)`,
     `[?word]` for low-confidence words) and the **measured fluency numbers**.
   - **One request writes the full feedback** (bands, summaries, evidence, tips, corrections, vocabulary
     upgrades, task note, improved answer). `JUDGE_SAMPLES - 1` more requests run in parallel and return
     **only the three bands** (`prompts/schema_bands.json`, a few tokens each).
   - `scoring.combine`: per criterion, the median of all requests rounded to the nearest half band. The
     fluency rule (`fluency_rule_band`) can only **lower** Fluency & Coherence by half a band, when
     measured delivery is at least a band worse than the judge's band; it never raises it.
   - Range: ±0.5 when requests disagree by a band or more; always shown as at least a half-band range.
   - Evidence gate: fewer than 15 words or 8 s of speech gives feedback but no band (`too_short`).
   - Overall: mean of the three scored criteria, rounded to a half band. Pronunciation is not scored yet.
3. The **Bangla summary** is made only when the learner opens it (`POST .../answers/{i}/bangla`,
   `prompts/bangla.md`), then stored in `grading.json`.

Every reply is checked for all required fields and retried once; a failed band check is dropped, a
failed feedback request fails the grading (the UI offers Retry). `grading.json` records the models,
latencies, token counts (`in`, `cached`, `out`) and cost.

## Judge model and settings

| Setting (`.env`) | Default | Notes |
|---|---|---|
| `JUDGE_PROVIDER` | `openrouter` | `gemini` uses the Gemini API directly (`GEMINI_API_KEY`) |
| `JUDGE_MODEL` | `anthropic/claude-haiku-5.5` | chosen by the team |
| `JUDGE_FALLBACK_MODEL` | `anthropic/claude-sonnet-5.5` | used only when Haiku fails; ~20× the price; `none` disables |
| `JUDGE_SAMPLES` | 3 | 1 full-feedback request + 2 band checks |
| `JUDGE_REASONING` | `off` | `low`/`medium`/`high` turn thinking on. Models that cannot switch it off (Sonnet 5.5, Gemini 4) automatically get `low`. |
| `JUDGE_PROVIDER_SORT` | `price` | OpenRouter routes to the cheapest provider; `throughput`/`latency` also possible |
| `JUDGE_CONCURRENCY` | 4 | answers graded at the same time |

The system prompt (`system.md` + `band_descriptors.md` + `anchors.md`) is identical for every request
and marked for prompt caching, so after the first request ~90% of the input is billed at the cache price.

History: Gemini 4 Hydrogen (direct) was the first judge. It took 30-100 s per answer, often returned
503s and hit quota limits, so the judge moved to Haiku 5.5 via OpenRouter.

## Cost and latency

Measured on real answers. One Haiku 5.5 request with the full prompt is ~5,500 input tokens.

| Setup | Time per answer | Cost per answer | Full test (16 answers) |
|---|---|---|---|
| 3 full-feedback requests, thinking on (first version) | ~17 s | ~$0.006 | ~$0.10 |
| **Now**: 1 full + 2 band checks, thinking off, caching, short lists, Bangla on demand | ~6-9 s | ~$0.0008-0.001 | ~$0.012-0.016 |

Where the old cost went: output tokens were ~73% of it (each of the 3 requests wrote ~1,200 thinking
tokens and ~1,700 feedback tokens). Adding Scribe transcription (~$0.04 per 10 minutes), a full mock
test now costs roughly $0.05-0.06 in total. A first request to a provider that has not cached the
prompt yet costs about twice as much.

Further options, not done: split the feedback into parallel smaller requests and stream results to
the UI (time to first band ~2-3 s), at the risk of parts of the feedback disagreeing slightly.

## How we checked the grading

There are no teacher scores yet, so these checks compare models and settings against each other,
not against real examiners.

### 1. Thinking off vs on (Haiku 5.5, 16 answers of one mock test)

Bands with thinking off were on average +0.09 band higher than with thinking on, never more than
0.5 apart (normal run-to-run variation). Thinking off was faster and half the cost; with thinking on,
two replies came back with a missing field. Decision: thinking off.

### 2. Calibration against stronger models (13 answers with ≥ 15 words)

Reference = mean of Claude Sonnet 5.5 and Gemini 4 Hydrogen, which agree closely with each other
(mean absolute difference 0.27 band). One full-feedback request per answer and model.

| Judge | Bias vs reference | Mean abs. diff | Cost per answer |
|---|---|---|---|
| Haiku 5.5, old prompt | **-0.40** (grammar -0.54) | 0.47 | $0.0007 |
| Haiku 5.5, old prompt, thinking low | -0.44 | 0.60 | $0.0010 |
| Gemini 3.8 Flash | -0.11 | 0.26 | $0.0009 |
| Sonnet 5.5 | -0.06 | 0.13 | $0.0146 |
| Gemini 4 Hydrogen | +0.06 | 0.13 | $0.0166 |
| **Haiku 5.5, new prompt** | **-0.22 to -0.28** (grammar -0.27 to -0.38) | 0.35-0.39 | $0.0008 |

Haiku was harsh mainly on grammar and vocabulary: it missed complex structures that were present
(relative clauses, "when" clauses), wrote "only simple sentences" when that was false, and counted a few
slips heavily. The team kept Haiku 5.5; the prompt was changed instead (`prompts/system.md`,
"How to calibrate"):

- Grammar: find and name the complex structures first, then judge accuracy; a few slips fit bands 6-7.
- Normal features of speech (starting with "And", "wanna", short replies, restarts) are not grammar errors.
- Vocabulary: less common words and collocations count in the learner's favour.
- A short answer limits Fluency & Coherence only, not Lexical Resource or Grammar.
- A starting point of band 6 for a relevant, understandable answer with some complex structures.
- Band 1-2 descriptors added; new anchors for Part 3 (band 7, short-but-capable band 6) and Part 2
  (band 6), written on topics that do not overlap the evaluation answers.

Remaining known issues: Haiku is still about a quarter band low on average and occasionally mislabels a
correct structure as an error. A fixed +0.25 correction on grammar and fluency was considered and not
applied.

### 3. ASR errors affect grades

The same answer graded from the CrisperWhisper and the Scribe transcript differed by up to half a band
where CrisperWhisper had misheard a content word. Transcript accuracy is part of grading accuracy.

### How to re-run the checks

- Model or prompt comparison: grade saved answers with `grader.grade_answer(question, analysis, judge,
  samples=1)` for each judge and compare bands; `tools/compare_asr.py` produces Scribe analyses of saved
  answers in `data/compare/`. Keep reference runs with expensive models to a minimum (Sonnet and
  Hydrogen cost ~$0.015 per answer).
- Prompt files are re-read on every request; no restart is needed after editing them.

## Still to do (validity)

1. **Official scored samples**: run 20-30 published IELTS speaking samples with examiner bands through
   the full pipeline; target mean absolute error ≤ 0.5 band. This is the main missing check.
2. Consistency: grade the same answers 5× and check the spread after the median.
3. Direction tests: inject errors, fillers or simpler words into good answers and check that only the
   matching criterion drops.
4. Teacher-scored answers (post-MVP), then fit the Stage B calibration (PLAN 2.6).
5. Test-level band like the real test (whole-band criteria, averaged and rounded) instead of the
   current word-weighted mean of per-answer half bands.
