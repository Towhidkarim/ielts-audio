"""CrisperWhisper 2.0 (verbatim ASR) on the CTranslate2 engine, with our own decode loop.

Why this route:
- the `crisperwhisper` package's fast engine needs a CTranslate2 fork that only ships for Linux;
- its PyTorch path NaNs in float16 and runs out of memory in float32 on a 4 GB GTX 1650;
- faster-whisper can run the converted weights, but its tokenizer drops every token above
  end-of-text, and CrisperWhisper writes fillers and sounds as exactly such tokens
  ([UM], [UH], [laughter], [breath] ...). So we use faster-whisper's building blocks
  (audio decoding, VAD, feature extraction) and CTranslate2's generate/align directly.

Per chunk of speech (<= 29 s, cut at silences):
    prompt = [verbatim_1..5] | [intended_1..5]  <|startoftranscript|><|en|><|transcribe|><|notimestamps|>
    tokens = generate(...)                       # text + filler/event tokens
    timings = align(...)                         # CrisperWhisper's supervised alignment heads

Env:
  ASR_COMPUTE_TYPE = int8_float16 (default) | int8 | float32   (avoid float16 on GTX 16xx)
  ASR_BEAM = 1 (default, greedy like CrisperWhisper's own decoder) | 5
"""
from __future__ import annotations

import json
import os
import string
import time
from pathlib import Path

import numpy as np

from ..paths import MODELS
from .base import ASR, Transcript, Word, classify

SR = 16000
FRAMES_PER_S = 50          # Whisper encoder: 20 ms per output frame
MAX_CHUNK_S = 29.0
_SIZES = {"turbo", "medium", "small", "large"}


# ---------------------------------------------------------------- model files

def _ensure_ct2(repo: str) -> Path:
    from crisperwhisper.converter import ensure_ct2_model

    path = Path(ensure_ct2_model(repo, quantization="float16", cache_dir=str(MODELS / "crisperwhisper")))
    _write_ct2_config(path)
    return path


def _write_ct2_config(path: Path) -> None:
    """Give CTranslate2 the config.json its own converter would have written.

    crisperwhisper's converter leaves the Hugging Face config.json in place, which upstream
    CTranslate2 cannot parse at generate time and which lacks `alignment_heads`. We keep the HF
    file as hf_config.json and write CrisperWhisper's supervised alignment heads, language token
    ids and suppressed tokens.
    """
    cfg_p, gen_p, hf_p = path / "config.json", path / "generation_config.json", path / "hf_config.json"
    cfg = json.loads(cfg_p.read_text())
    if "lang_ids" in cfg and "alignment_heads" in cfg and "model_type" not in cfg:
        return
    if not hf_p.exists():
        hf_p.write_text(json.dumps(cfg, indent=2))
    gen = json.loads(gen_p.read_text())
    import tokenizers
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    tok = tokenizers.Tokenizer.from_file(str(path / "tokenizer.json"))
    lang_ids = sorted(i for i in (tok.token_to_id(f"<|{c}|>") for c in _LANGUAGE_CODES) if i is not None)
    cfg_p.write_text(json.dumps({
        "alignment_heads": gen["alignment_heads"],
        "lang_ids": lang_ids,
        "suppress_ids": gen.get("suppress_tokens") or [],
        "suppress_ids_begin": gen.get("begin_suppress_tokens") or [],
    }))


# ---------------------------------------------------------------- chunking

def _chunks(audio: np.ndarray) -> list[tuple[int, int]]:
    """Split audio into <= 29 s windows (sample ranges) cut at silences found by Silero VAD."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    if len(audio) <= MAX_CHUNK_S * SR:
        return [(0, len(audio))]
    spans = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=300, speech_pad_ms=200,
                                                    max_speech_duration_s=MAX_CHUNK_S))
    if not spans:
        return [(0, min(len(audio), int(MAX_CHUNK_S * SR)))]
    out, start, end = [], spans[0]["start"], spans[0]["end"]
    for s in spans[1:]:
        if (s["end"] - start) / SR <= MAX_CHUNK_S:
            end = s["end"]
        else:
            out.append((start, end))
            start, end = s["start"], s["end"]
    out.append((start, end))
    return out


# ---------------------------------------------------------------- ASR

class CrisperASR(ASR):
    def __init__(self, model: str = "turbo", device: str = "cuda"):
        import ctranslate2
        import tokenizers
        from faster_whisper.feature_extractor import FeatureExtractor

        repo = f"nyralabs/CrisperWhisper2.0_{model}" if model in _SIZES else model
        self.name = f"crisper/{repo.split('/')[-1]}"
        path = _ensure_ct2(repo)
        compute = os.environ.get("ASR_COMPUTE_TYPE", "int8_float16" if device == "cuda" else "int8")
        self.beam = int(os.environ.get("ASR_BEAM", "1"))
        self.model = ctranslate2.models.Whisper(str(path), device=device, compute_type=compute)
        self.tok = tokenizers.Tokenizer.from_file(str(path / "tokenizer.json"))
        self.fe = FeatureExtractor(feature_size=self.model.n_mels)
        gen = json.loads((path / "generation_config.json").read_text())
        self.suppress = gen.get("suppress_tokens") or []

        t = self.tok.token_to_id
        self.eot = t("<|endoftext|>")
        self.sot_seq = [t("<|startoftranscript|>"), t("<|en|>"), t("<|transcribe|>")]
        self.no_ts = t("<|notimestamps|>")
        added = json.loads((path / "added_tokens.json").read_text())
        # Fillers and vocal events are real output; mode/prompt markers are not.
        self.keep = {v for k, v in added.items() if k.startswith("[") and not k.startswith(("[verbatim", "[intended"))}
        self.drop = {v for k, v in added.items() if v not in self.keep}
        self.mode_ids = {
            m: [t(f"[{m}_{i}]") for i in range(1, 6)] for m in ("verbatim", "intended")
        }

    # ------------------------------------------------------------ helpers

    def _is_text(self, tid: int) -> bool:
        return (tid < self.eot) or (tid in self.keep)

    def _piece(self, tid: int) -> str:
        if tid in self.keep:
            return " " + self.tok.id_to_token(tid)
        return self.tok.decode([tid], skip_special_tokens=False)

    def _split_words(self, tokens: list[int]) -> list[list[int]]:
        """Group token ids into words: a new word starts at a leading space or a filler/event token."""
        words: list[list[int]] = []
        for tid in tokens:
            piece = self._piece(tid)
            starts_word = tid in self.keep or piece.startswith(" ") or not words
            if words and words[-1][-1] in self.keep:
                starts_word = True
            if starts_word and piece.strip() and all(c in string.punctuation for c in piece.strip()) and words:
                starts_word = False   # trailing punctuation sticks to the previous word
            if starts_word:
                words.append([tid])
            else:
                words[-1].append(tid)
        return words

    def _decode_chunk(self, audio: np.ndarray, mode: str):
        import ctranslate2
        from faster_whisper.audio import pad_or_trim

        feats = self.fe(audio)
        n_frames = min(feats.shape[-1], 3000)
        feats = pad_or_trim(feats)
        sv = ctranslate2.StorageView.from_array(np.ascontiguousarray(feats[None], dtype=np.float32))
        enc = self.model.encode(sv, to_cpu=False)
        prompt = self.mode_ids[mode] + self.sot_seq + [self.no_ts]
        res = self.model.generate(
            enc, [prompt], beam_size=self.beam, max_length=448, return_scores=True,
            return_no_speech_prob=True, suppress_blank=True, suppress_tokens=self.suppress,
        )[0]
        tokens = [t for t in res.sequences_ids[0] if self._is_text(t)]
        meta = {"no_speech_prob": round(res.no_speech_prob, 3),
                "avg_logprob": round(res.scores[0] / max(1, len(tokens) + 1), 3)}
        if not tokens:
            return [], meta
        # num_frames = mel frames (align() halves it internally to encoder frames), as in faster-whisper.
        # The mode tags are part of the start sequence because the alignment heads were trained with them.
        al = self.model.align(enc, self.mode_ids[mode] + self.sot_seq + [self.no_ts], [tokens], [n_frames],
                              median_filter_width=7)[0]
        text_idx = np.array([p[0] for p in al.alignments])
        time_idx = np.array([p[1] for p in al.alignments])
        probs = np.array(al.text_token_probs)

        word_toks = self._split_words(tokens)
        bounds = np.cumsum([0] + [len(w) for w in word_toks])
        jumps = np.pad(np.diff(text_idx), (1, 0), constant_values=1).astype(bool)
        jump_t = time_idx[jumps] / FRAMES_PER_S
        out = []
        for i, wt in enumerate(word_toks):
            a, b = bounds[i], bounds[i + 1]
            start = float(jump_t[a]) if a < len(jump_t) else float(jump_t[-1])
            end = float(jump_t[b]) if b < len(jump_t) else n_frames / 2 / FRAMES_PER_S
            text = "".join(self._piece(t) for t in wt).strip()
            if not text:
                continue  # bare-space token: kept for alignment, not a word
            # align() gives no meaningful probability for filler/event tokens
            p = None if wt[0] in self.keep else (float(probs[a:b].mean()) if b > a else None)
            out.append((text, start, max(end, start), p))
        return out, meta

    # ------------------------------------------------------------ API

    def transcribe(self, audio_path: str, mode: str = "verbatim") -> Transcript:
        from faster_whisper.audio import decode_audio

        if mode not in self.mode_ids:
            raise ValueError(f"mode must be verbatim or intended, not {mode!r}")
        t0 = time.time()
        audio = decode_audio(audio_path, sampling_rate=SR)
        words: list[Word] = []
        chunks_meta = []
        for s, e in _chunks(audio):
            items, meta = self._decode_chunk(audio[s:e], mode)
            off = s / SR
            meta.update(start=round(off, 2), end=round(e / SR, 2), n_words=len(items))
            chunks_meta.append(meta)
            for text, ws, we, p in items:
                words.append(Word(text, round(off + ws, 3), round(off + we, 3),
                                  None if p is None else round(p, 3), classify(text)))
        return Transcript(
            text=" ".join(w.text for w in words),
            words=words,
            model=self.name,
            mode=mode,
            duration_s=round(len(audio) / SR, 2),
            runtime_s=round(time.time() - t0, 2),
            meta={"engine": "ctranslate2", "beam": self.beam, "chunks": chunks_meta},
        )
