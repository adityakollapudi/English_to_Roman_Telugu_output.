"""One-time conversion of the official IndicXlit (indic -> en) fairseq checkpoint
into safetensors + JSON so the backend can run it with plain PyTorch.

Why: the official package needs `fairseq`, which has no Windows or Python 3.11
builds. The checkpoint itself is a standard fairseq Transformer.

Safety: fairseq checkpoints are pickles. We unpickle with an allow-list: only the
classes needed to rebuild tensors are resolved; any other class (argparse /
omegaconf config objects) is replaced by an inert stand-in, so no arbitrary code
from the file can run. The backend itself only ever reads the safetensors output.

Usage (from backend/):
    python scripts/download_models.py   # downloads indicxlit.pt (or do it manually)
    python scripts/convert_indicxlit.py model_cache/indicxlit-indic-en
"""

import json
import pickle
import sys
import types
from pathlib import Path

import torch
from safetensors.torch import save_file

_ALLOWED = {
    ("collections", "OrderedDict"),
    ("torch._utils", "_rebuild_tensor_v2"),
    ("torch._utils", "_rebuild_parameter"),
    ("torch", "FloatStorage"),
    ("torch", "HalfStorage"),
    ("torch", "LongStorage"),
    ("torch", "IntStorage"),
    ("torch", "ByteStorage"),
    ("torch", "BoolStorage"),
    ("torch", "Size"),
    ("torch", "float32"),
    ("torch", "float16"),
    ("torch.serialization", "_get_layout"),
    ("torch", "strided"),
    ("argparse", "Namespace"),
    ("builtins", "set"),
    ("builtins", "slice"),
}


class _Inert:
    """Stand-in for any non-allow-listed class: records state, executes nothing."""

    def __init__(self, *args, **kwargs):
        self._args = args
        self._kwargs = kwargs

    def __setstate__(self, state):
        self._state = state

    def __call__(self, *args, **kwargs):
        return _Inert(*args, **kwargs)


class _RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in _ALLOWED:
            return super().find_class(module, name)
        return type(f"Inert_{module}_{name}".replace(".", "_"), (_Inert,), {})


_restricted_pickle = types.ModuleType("restricted_pickle")
_restricted_pickle.Unpickler = _RestrictedUnpickler
_restricted_pickle.load = lambda f, **kw: _RestrictedUnpickler(f, **kw).load()
_restricted_pickle.__name__ = "pickle"


def _arch_from_checkpoint(ckpt: dict) -> dict:
    args = ckpt.get("args")
    if args is None and isinstance(ckpt.get("cfg"), dict):
        args = ckpt["cfg"].get("model")  # newer fairseq stores args under cfg["model"]
    if args is None or not hasattr(args, "encoder_layers"):
        raise SystemExit("Checkpoint has no model args; inspect it manually.")
    a = vars(args)
    keys = [
        "arch", "encoder_layers", "decoder_layers", "encoder_embed_dim", "decoder_embed_dim",
        "encoder_ffn_embed_dim", "decoder_ffn_embed_dim", "encoder_attention_heads",
        "decoder_attention_heads", "encoder_normalize_before", "decoder_normalize_before",
        "share_decoder_input_output_embed", "share_all_embeddings", "activation_fn",
        "max_source_positions", "max_target_positions", "no_scale_embedding",
        "layernorm_embedding", "no_token_positional_embeddings", "learned_pos",
        "encoder_learned_pos", "decoder_learned_pos", "dropout", "encoder_langtok",
        "decoder_langtok", "lang_pairs", "langs", "lang_dict",
    ]
    return {k: a.get(k) for k in keys}


def main(folder: str) -> None:
    folder = Path(folder)
    ckpt = torch.load(folder / "indicxlit.pt", map_location="cpu", pickle_module=_restricted_pickle,
                      weights_only=False)
    state = {k: v.contiguous() for k, v in ckpt["model"].items() if isinstance(v, torch.Tensor)}
    arch = _arch_from_checkpoint(ckpt)
    shapes = {k: list(v.shape) for k, v in state.items()}
    print(json.dumps(arch, indent=2, default=str))
    print(f"{len(state)} tensors")
    for k in list(shapes)[:12] + [k for k in shapes if "embed" in k or "output_projection" in k]:
        print(k, shapes[k])

    if "--inspect" in sys.argv:
        return
    save_file(state, str(folder / "model.safetensors"))
    (folder / "config.json").write_text(json.dumps(arch, indent=2, default=str), encoding="utf-8")
    print("wrote model.safetensors and config.json")


if __name__ == "__main__":
    main(sys.argv[1])
