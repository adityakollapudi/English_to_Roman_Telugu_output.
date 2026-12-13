"""Download (and prepare) the Phase 2 models into backend/model_cache.

Usage (from backend/, venv active, HF_TOKEN set in .env):
    python scripts/download_models.py

1. IndicTrans2 en->indic (gated): downloaded at the pinned revision.
2. IndicXlit indic->en (MIT): official checkpoint from huggingface.co/ai4bharat/IndicXlit,
   then converted to safetensors by convert_indicxlit.py.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from huggingface_hub import hf_hub_download, snapshot_download  # noqa: E402

from app.config import get_settings  # noqa: E402

XLIT_REPO = "ai4bharat/IndicXlit"
XLIT_REVISION = "e7049fe725b11c0a187d42edeb2f56aa1ffee5fd"
XLIT_FILES = {
    "indicxlit-indic-en-v1.0/transformer/indicxlit.pt": "indicxlit.pt",
    "indicxlit-indic-en-v1.0/corpus-bin/dict.te.txt": "dict.te.txt",
    "indicxlit-indic-en-v1.0/corpus-bin/dict.en.txt": "dict.en.txt",
}


def download_indictrans2(s) -> None:
    from huggingface_hub import get_token

    if Path(s.indictrans2_model).is_dir():
        print(f"IndicTrans2: using local folder {s.indictrans2_model} (no download).")
        return

    # .env HF_TOKEN wins; otherwise a token saved by `huggingface-cli login` is used.
    if not (s.hf_token or get_token()):
        print("!! No Hugging Face token found. IndicTrans2 is gated:")
        print(f"   1) open https://huggingface.co/{s.indictrans2_model} and accept the terms")
        print("   2) create a READ token at https://huggingface.co/settings/tokens")
        print("   3) either put it in backend/.env as HF_TOKEN=hf_...  (and SAVE the file)")
        print("      or run:  .venv\\Scripts\\huggingface-cli login")
        print("   then re-run this script")
        return
    print(f"Downloading {s.indictrans2_model}@{s.indictrans2_revision[:8]} ...")
    snapshot_download(
        s.indictrans2_model,
        revision=s.indictrans2_revision,
        token=s.hf_token or None,
        cache_dir=s.model_cache_dir,
        allow_patterns=["*.json", "*.py", "model.SRC", "model.TGT", "model.safetensors", "LICENSE"],
    )
    print("IndicTrans2 ready.")


def download_indicxlit(s) -> None:
    target = Path(s.indicxlit_dir)
    target.mkdir(parents=True, exist_ok=True)
    if (target / "model.safetensors").exists():
        print("IndicXlit already prepared.")
        return
    for remote, local in XLIT_FILES.items():
        path = hf_hub_download(XLIT_REPO, remote, revision=XLIT_REVISION, cache_dir=s.model_cache_dir)
        (target / local).write_bytes(Path(path).read_bytes())
    script = Path(__file__).with_name("convert_indicxlit.py")
    subprocess.run([sys.executable, str(script), str(target)], check=True)
    print("IndicXlit ready.")


if __name__ == "__main__":
    settings = get_settings()
    download_indicxlit(settings)
    download_indictrans2(settings)
