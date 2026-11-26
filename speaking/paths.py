"""Keep every model download and cache in one models folder, never on C:.

The folder is IELTS_MODELS_DIR (env or .env), defaulting to Z:\\ielts-audio\\models because
the project drive (S:) is nearly full. Import this module before importing torch,
transformers, huggingface_hub, kokoro, faster-whisper etc. `import speaking` does it automatically.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MODELS = Path(os.environ.get("IELTS_MODELS_DIR", r"Z:\ielts-audio\models"))

_CACHE_DIRS = {
    "HF_HOME": MODELS / "hf",                 # Hugging Face hub (Kokoro, wav2vec2, CrisperWhisper)
    "TORCH_HOME": MODELS / "torch",           # torch.hub
    "XDG_CACHE_HOME": MODELS / "cache",       # misc libraries that follow XDG
    "PIP_CACHE_DIR": MODELS / "pip-cache",
    "TORCHINDUCTOR_CACHE_DIR": MODELS / "cache" / "torchinductor",
    "TRITON_CACHE_DIR": MODELS / "cache" / "triton",
    "CRISPERWHISPER_CACHE": MODELS / "crisperwhisper",   # converted CTranslate2 models
}

for var, path in _CACHE_DIRS.items():
    os.environ.setdefault(var, str(path))
    Path(os.environ[var]).mkdir(parents=True, exist_ok=True)


def _register_nvidia_dlls() -> None:
    """Windows: make pip-installed CUDA libraries (nvidia-cublas-cu12, nvidia-cudnn-cu12) loadable.

    CTranslate2 (faster-whisper) loads cublas64_12.dll / cudnn*.dll by name, so their
    bin folders must be on the DLL search path.
    """
    if os.name != "nt":
        return
    import site
    import sys

    roots = [Path(p) / "nvidia" for p in site.getsitepackages() + [site.getusersitepackages()]]
    roots.append(Path(sys.prefix) / "Lib" / "site-packages" / "nvidia")
    for root in roots:
        if not root.is_dir():
            continue
        for bin_dir in root.glob("*/bin"):
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


_register_nvidia_dlls()
