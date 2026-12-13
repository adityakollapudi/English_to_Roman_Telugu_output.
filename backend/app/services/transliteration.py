"""IndicXlit Telugu -> Roman transliteration engine, without fairseq.

The official `ai4bharat-transliteration` package depends on fairseq, which cannot
be installed on Windows / Python 3.11. The IndicXlit model itself is a standard
fairseq Transformer, so this module re-implements just the inference path in plain
PyTorch and loads the official weights (converted once to safetensors by
scripts/convert_indicxlit.py).

Faithful to the official pipeline (ai4bharat/transliteration/transformer):
  * words are matched with a Telugu-script regex; everything else (English words,
    punctuation, digits, emoji) is passed through unchanged
  * Indic punctuation / numerals are mapped to Latin first
  * each word -> "__te__ c h a r s" + </s>, decoded with beam search (beam 4)
  * the official optional "rescore" step (English word-frequency dictionaries) is
    not used: it targets English words, not Romanised Telugu.
"""

import json
import logging
import math
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

from app.config import Settings

from .engines.base import EngineError, EngineUnavailableError, TransliterationEngine

logger = logging.getLogger("teluguconnect.indicxlit")

LANG_LIST = ["en", "as", "bn", "brx", "gom", "gu", "hi", "kn", "ks", "mai", "ml",
             "mni", "mr", "ne", "or", "pa", "sa", "sd", "si", "ta", "te", "ur"]
SPECIALS = ["<s>", "<pad>", "</s>", "<unk>"]
BOS, PAD, EOS, UNK = 0, 1, 2, 3

_TELUGU_WORD = re.compile(r"[ఀ-౿]+")
_TELUGU_DIGITS = str.maketrans({chr(0x0C66 + i): str(i) for i in range(10)})
_INDIC_PUNCT = str.maketrans({"।": ".", "॥": "."})  # danda, double danda
_SENTENCE_START = re.compile(r"(^|[.!?]\s+|\n)([a-z])")


def load_fairseq_dict(path: Path) -> list[str]:
    symbols = list(SPECIALS)
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            symbols.append(line.rsplit(" ", 1)[0])
    symbols += [f"__{lang}__" for lang in LANG_LIST]
    return symbols


def sentence_case(text: str) -> str:
    return _SENTENCE_START.sub(lambda m: m.group(1) + m.group(2).upper(), text)


def _build_model(cfg: dict, src_vocab: int, tgt_vocab: int):
    import torch
    from torch import nn
    import torch.nn.functional as F

    d = cfg["encoder_embed_dim"]
    heads = cfg["encoder_attention_heads"]
    pre_norm = bool(cfg.get("encoder_normalize_before"))
    ln_embed = bool(cfg.get("layernorm_embedding"))
    act = F.gelu if cfg.get("activation_fn") == "gelu" else F.relu
    embed_scale = 1.0 if cfg.get("no_scale_embedding") else math.sqrt(d)
    max_pos = max(cfg.get("max_source_positions") or 256, cfg.get("max_target_positions") or 256)

    def sinusoidal(num: int, dim: int, padding_idx: int):
        half = dim // 2
        step = math.log(10000) / (half - 1)
        freqs = torch.exp(torch.arange(half, dtype=torch.float) * -step)
        args = torch.arange(num, dtype=torch.float)[:, None] * freqs[None, :]
        emb = torch.cat([torch.sin(args), torch.cos(args)], dim=1)
        if dim % 2 == 1:
            emb = torch.cat([emb, torch.zeros(num, 1)], dim=1)
        emb[padding_idx] = 0
        return emb

    pos_table = sinusoidal(max_pos + PAD + 1, d, PAD)

    def positions(tokens):
        mask = tokens.ne(PAD).long()
        return pos_table[(torch.cumsum(mask, dim=1) * mask + PAD)]

    class MHA(nn.Module):
        def __init__(self):
            super().__init__()
            self.q_proj, self.k_proj, self.v_proj, self.out_proj = (nn.Linear(d, d) for _ in range(4))

        def forward(self, q_in, kv_in, key_pad_mask=None, causal=False):
            b, tq, _ = q_in.shape
            tk = kv_in.shape[1]
            hd = d // heads
            q = self.q_proj(q_in).view(b, tq, heads, hd).transpose(1, 2) * hd ** -0.5
            k = self.k_proj(kv_in).view(b, tk, heads, hd).transpose(1, 2)
            v = self.v_proj(kv_in).view(b, tk, heads, hd).transpose(1, 2)
            attn = q @ k.transpose(-1, -2)
            if key_pad_mask is not None:
                attn = attn.masked_fill(key_pad_mask[:, None, None, :], float("-inf"))
            if causal:
                future = torch.ones(tq, tk, dtype=torch.bool).triu(1)
                attn = attn.masked_fill(future, float("-inf"))
            out = attn.softmax(-1) @ v
            return self.out_proj(out.transpose(1, 2).reshape(b, tq, d))

    class EncLayer(nn.Module):
        def __init__(self):
            super().__init__()
            self.self_attn = MHA()
            self.self_attn_layer_norm = nn.LayerNorm(d)
            self.fc1 = nn.Linear(d, cfg["encoder_ffn_embed_dim"])
            self.fc2 = nn.Linear(cfg["encoder_ffn_embed_dim"], d)
            self.final_layer_norm = nn.LayerNorm(d)

        def forward(self, x, pad_mask):
            r = x
            x = self.self_attn_layer_norm(x) if pre_norm else x
            x = r + self.self_attn(x, x, pad_mask)
            x = x if pre_norm else self.self_attn_layer_norm(x)
            r = x
            x = self.final_layer_norm(x) if pre_norm else x
            x = r + self.fc2(act(self.fc1(x)))
            return x if pre_norm else self.final_layer_norm(x)

    class DecLayer(EncLayer):
        def __init__(self):
            super().__init__()
            self.encoder_attn = MHA()
            self.encoder_attn_layer_norm = nn.LayerNorm(d)

        def forward(self, x, enc, enc_pad_mask):
            r = x
            x = self.self_attn_layer_norm(x) if pre_norm else x
            x = r + self.self_attn(x, x, causal=True)
            x = x if pre_norm else self.self_attn_layer_norm(x)
            r = x
            x = self.encoder_attn_layer_norm(x) if pre_norm else x
            x = r + self.encoder_attn(x, enc, enc_pad_mask)
            x = x if pre_norm else self.encoder_attn_layer_norm(x)
            r = x
            x = self.final_layer_norm(x) if pre_norm else x
            x = r + self.fc2(act(self.fc1(x)))
            return x if pre_norm else self.final_layer_norm(x)

    class Encoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.embed_tokens = nn.Embedding(src_vocab, d, padding_idx=PAD)
            if ln_embed:
                self.layernorm_embedding = nn.LayerNorm(d)
            self.layers = nn.ModuleList(EncLayer() for _ in range(cfg["encoder_layers"]))
            if pre_norm:
                self.layer_norm = nn.LayerNorm(d)

        def forward(self, tokens):
            pad_mask = tokens.eq(PAD)
            x = embed_scale * self.embed_tokens(tokens) + positions(tokens)
            if ln_embed:
                x = self.layernorm_embedding(x)
            for layer in self.layers:
                x = layer(x, pad_mask)
            return (self.layer_norm(x) if pre_norm else x), pad_mask

    class Decoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.embed_tokens = nn.Embedding(tgt_vocab, d, padding_idx=PAD)
            if ln_embed:
                self.layernorm_embedding = nn.LayerNorm(d)
            self.layers = nn.ModuleList(DecLayer() for _ in range(cfg["decoder_layers"]))
            if pre_norm:
                self.layer_norm = nn.LayerNorm(d)
            self.output_projection = nn.Linear(d, tgt_vocab, bias=False)

        def forward(self, tokens, enc, enc_pad_mask):
            x = embed_scale * self.embed_tokens(tokens) + positions(tokens)
            if ln_embed:
                x = self.layernorm_embedding(x)
            for layer in self.layers:
                x = layer(x, enc, enc_pad_mask)
            x = self.layer_norm(x) if pre_norm else x
            return self.output_projection(x)

    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = Encoder()
            self.decoder = Decoder()

    return Model()


class IndicXlitEngine(TransliterationEngine):
    name = "indicxlit"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model = None
        self._torch = None
        self._normalizer = None
        self._load_error: str | None = None
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, str] = OrderedDict()

    # ---- lifecycle -------------------------------------------------------
    def load(self) -> None:
        start = time.perf_counter()
        try:
            import torch
            from safetensors.torch import load_file

            folder = Path(self._settings.indicxlit_dir)
            for required in ("model.safetensors", "config.json", "dict.te.txt", "dict.en.txt"):
                if not (folder / required).exists():
                    raise FileNotFoundError(
                        f"{folder / required} missing - run scripts/download_models.py"
                    )
            cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
            self._src_symbols = load_fairseq_dict(folder / "dict.te.txt")
            self._tgt_symbols = load_fairseq_dict(folder / "dict.en.txt")
            self._src_index = {s: i for i, s in enumerate(self._src_symbols)}

            state = load_file(str(folder / "model.safetensors"))
            if "decoder.output_projection.weight" not in state:
                state["decoder.output_projection.weight"] = state["decoder.embed_tokens.weight"]
            state = {k: v for k, v in state.items() if not k.endswith(("_float_tensor", ".version"))}

            src_vocab = state["encoder.embed_tokens.weight"].shape[0]
            tgt_vocab = state["decoder.embed_tokens.weight"].shape[0]
            if src_vocab != len(self._src_symbols) or tgt_vocab != len(self._tgt_symbols):
                raise ValueError(
                    f"vocab mismatch: checkpoint {src_vocab}/{tgt_vocab}, "
                    f"dicts {len(self._src_symbols)}/{len(self._tgt_symbols)}"
                )
            model = _build_model(cfg, src_vocab, tgt_vocab)
            model.load_state_dict(state, strict=True)
            model.eval()

            try:  # same normaliser the official package uses
                from indicnlp.normalize.indic_normalize import IndicNormalizerFactory

                self._normalizer = IndicNormalizerFactory().get_normalizer("te")
            except Exception:
                logger.warning("indicnlp normaliser unavailable; continuing without it")

            self._torch = torch
            self._model = model
            logger.info("loaded indicxlit seconds=%.1f", time.perf_counter() - start)
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            logger.error("load_failed engine=indicxlit error=%s", self._load_error)

    def is_ready(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> str | None:
        return self._load_error

    # ---- inference -------------------------------------------------------
    def _encode(self, word: str) -> list[int]:
        ids = [self._src_index["__te__"]]
        ids += [self._src_index.get(ch, UNK) for ch in word]
        return ids + [EOS]

    def _beam_search(self, words: list[str]) -> list[str]:
        """Batched beam search over several words at once (one decoder call per step)."""
        torch = self._torch
        beam = self._settings.indicxlit_beam
        encoded = [self._encode(w) for w in words]
        width = max(len(e) for e in encoded)
        src = torch.tensor([e + [PAD] * (width - len(e)) for e in encoded])
        enc, enc_mask = self._model.encoder(src)

        n_lang = len(LANG_LIST)
        banned = [BOS, PAD, UNK] + list(range(len(self._tgt_symbols) - n_lang, len(self._tgt_symbols)))
        max_lens = [min(3 * len(w) + 10, 100) for w in words]

        # Per word: active hypotheses (token lists starting with </s>, as in fairseq) and scores.
        hyps = [[[EOS]] for _ in words]
        scores = [[0.0] for _ in words]
        finished: list[list[tuple[float, list[int]]]] = [[] for _ in words]
        done = [False] * len(words)

        for step in range(max(max_lens)):
            rows, owners = [], []
            for w, (hs, is_done) in enumerate(zip(hyps, done)):
                if not is_done:
                    rows.extend(hs)
                    owners.extend([w] * len(hs))
            if not rows:
                break
            owner_t = torch.tensor(owners)
            logits = self._model.decoder(torch.tensor(rows), enc[owner_t], enc_mask[owner_t])[:, -1, :]
            logp = logits.log_softmax(-1)
            logp[:, banned] = float("-inf")
            vocab = logp.shape[1]

            offset = 0
            for w in range(len(words)):
                if done[w]:
                    continue
                n = len(hyps[w])
                total = torch.tensor(scores[w])[:, None] + logp[offset: offset + n]
                offset += n
                top_scores, top_idx = total.view(-1).topk(min(2 * beam, total.numel()))
                new_h, new_s = [], []
                for sc, idx in zip(top_scores.tolist(), top_idx.tolist()):
                    h, tok = divmod(idx, vocab)
                    if tok == EOS:
                        finished[w].append((sc / (step + 1), hyps[w][h][1:]))  # length-normalised
                    else:
                        new_h.append(hyps[w][h] + [tok])
                        new_s.append(sc)
                    if len(new_h) == beam:
                        break
                hyps[w], scores[w] = new_h, new_s
                if len(finished[w]) >= beam or not new_h or step + 1 >= max_lens[w]:
                    done[w] = True
                    if not finished[w]:
                        finished[w] = [(s / (step + 1), h[1:]) for s, h in zip(new_s, new_h)]

        results = []
        for cands in finished:
            best = max(cands, key=lambda x: x[0])[1] if cands else []
            results.append("".join(self._tgt_symbols[t] for t in best if UNK < t < len(self._tgt_symbols)))
        return results

    def _words(self, words: list[str]) -> dict[str, str]:
        out, todo = {}, []
        for w in dict.fromkeys(words):
            cached = self._cache.get(w)
            if cached is not None:
                self._cache.move_to_end(w)
                out[w] = cached
            else:
                todo.append(w)
        for i in range(0, len(todo), 64):  # bound memory for very long messages
            chunk = todo[i: i + 64]
            # Normalise each Telugu word on its own: on whole text the indicnlp
            # normaliser turns ":" into visarga, corrupting times like 06:45.
            normalised = [self._normalizer.normalize(w) if self._normalizer else w for w in chunk]
            for w, r in zip(chunk, self._beam_search(normalised)):
                out[w] = r
                self._cache[w] = r
        while len(self._cache) > 5000:
            self._cache.popitem(last=False)
        return out

    def to_roman(self, telugu_text: str) -> str:
        if not self.is_ready():
            raise EngineUnavailableError("Transliteration model is not loaded. Check /health and server logs.")
        text = telugu_text.translate(_INDIC_PUNCT).translate(_TELUGU_DIGITS)
        try:
            words = _TELUGU_WORD.findall(text)
            if not words:
                return sentence_case(text)
            with self._lock, self._torch.inference_mode():
                mapping = self._words(words)
            out = _TELUGU_WORD.sub(lambda m: mapping[m.group(0)], text)
        except Exception as exc:
            logger.exception("inference_failed type=%s", type(exc).__name__)
            raise EngineError("Transliteration failed.") from exc
        return sentence_case(out)
