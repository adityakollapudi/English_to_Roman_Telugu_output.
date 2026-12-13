"""IndicTrans2 English -> Telugu translation engine (Hugging Face port).

Model: ai4bharat/indictrans2-en-indic-dist-200M (gated on Hugging Face: accept the
licence on the model page and set HF_TOKEN). The model uses custom code
(`trust_remote_code=True`), so the revision is pinned to a reviewed commit.
"""

import logging
import re
import threading
import time

from app.config import Settings

from .engines.base import EngineError, EngineUnavailableError, Tone, TranslationEngine
from .text_processing import Piece, postprocess, split_pieces
from .tone import to_casual

logger = logging.getLogger("teluguconnect.indictrans2")

SRC_LANG = "eng_Latn"
TGT_LANG = "tel_Telu"

# Candidate sentence boundaries: end punctuation (+ optional emoji) then whitespace.
_SENTENCE_END = re.compile(r"[.!?…]+(?:\s*[\U0001F000-\U0001FAFF☀-➿️]+)*\s+")
# Never split after these ("Dr. Rao", "10 a.m. tomorrow").
_NO_SPLIT_AFTER = {"dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st", "vs", "etc", "no",
                   "a.m", "p.m", "e.g", "i.e", "approx", "dept", "govt", "ltd", "rs"}


def _split_line(line: str) -> list[str]:
    sentences, start = [], 0
    for m in _SENTENCE_END.finditer(line):
        before = line[start: m.start()].split()
        last = before[-1].lower().rstrip(".") if before else ""
        if line[m.start()] == "." and (last in _NO_SPLIT_AFTER or len(last) == 1):
            continue
        sentences.append(line[start: m.end()].strip())
        start = m.end()
    if line[start:].strip():
        sentences.append(line[start:].strip())
    return sentences


def split_sentences(text: str) -> list[list[str]]:
    """Return paragraphs (split on newlines), each a list of sentences."""
    return [_split_line(line.strip()) if line.strip() else [] for line in text.split("\n")]


class IndicTrans2Engine(TranslationEngine):
    name = "indictrans2"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model = None
        self._tokenizer = None
        self._processor = None
        self._torch = None
        self._load_error: str | None = None
        # The model is not safe to call from several threads at once on CPU and
        # parallel calls would not be faster anyway; serialise inference.
        self._lock = threading.Lock()

    # ---- lifecycle -------------------------------------------------------
    def load(self) -> None:
        start = time.perf_counter()
        try:
            import torch
            from IndicTransToolkit.processor import IndicProcessor
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

            s = self._settings
            if s.torch_num_threads:
                torch.set_num_threads(s.torch_num_threads)
            common = dict(
                revision=s.indictrans2_revision,
                trust_remote_code=True,
                token=s.hf_token or None,
                cache_dir=s.model_cache_dir,
            )
            self._tokenizer = AutoTokenizer.from_pretrained(s.indictrans2_model, **common)
            self._model = AutoModelForSeq2SeqLM.from_pretrained(
                s.indictrans2_model, torch_dtype=torch.float32, **common
            ).to("cpu")
            self._model.eval()
            self._processor = IndicProcessor(inference=True)
            self._torch = torch
            self._translate_batch(["Hello."])  # warm-up so the first user request isn't slower
            logger.info(
                "loaded model=%s revision=%s seconds=%.1f",
                s.indictrans2_model,
                s.indictrans2_revision,
                time.perf_counter() - start,
            )
        except Exception as exc:  # keep the API up and report "degraded"
            self._load_error = f"{type(exc).__name__}: {exc}"
            logger.error("load_failed model=%s error=%s", self._settings.indictrans2_model, self._load_error)

    def is_ready(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> str | None:
        return self._load_error

    # ---- inference -------------------------------------------------------
    def _translate_batch(self, sentences: list[str]) -> list[str]:
        batch = self._processor.preprocess_batch(sentences, src_lang=SRC_LANG, tgt_lang=TGT_LANG)
        inputs = self._tokenizer(
            batch,
            truncation=True,
            padding="longest",
            return_tensors="pt",
            return_attention_mask=True,
        )
        with self._torch.inference_mode():
            generated = self._model.generate(
                **inputs,
                use_cache=True,
                min_length=0,
                # Telugu output is rarely > 2.5x the input tokens. Capping it stops a
                # looping generation early instead of running to 256 tokens (~30 s on CPU).
                max_length=min(256, 3 * inputs["input_ids"].shape[1] + 16),
                num_beams=self._settings.indictrans2_num_beams,
                num_return_sequences=1,
            )
        decoded = self._tokenizer.batch_decode(
            generated, skip_special_tokens=True, clean_up_tokenization_spaces=True
        )
        return self._processor.postprocess_batch(decoded, lang=TGT_LANG)

    def translate(self, text: str, tone: Tone) -> str:
        if not self.is_ready():
            raise EngineUnavailableError("Translation model is not loaded. Check /health and server logs.")

        # paragraphs -> sentences -> pieces (Telugu clauses are kept as typed)
        structure = [[split_pieces(s) for s in p] for p in split_sentences(text)]
        to_model = [
            piece for p in structure for s in p for piece in s
            if isinstance(piece, Piece) and piece.translate
        ]
        try:
            with self._lock:
                outputs = self._translate_batch([pc.model_input for pc in to_model]) if to_model else []
        except Exception as exc:
            logger.exception("inference_failed type=%s", type(exc).__name__)
            raise EngineError("Translation failed.") from exc
        results = dict(zip(map(id, to_model), outputs))

        lines = []
        for paragraph in structure:
            sentences = []
            for pieces in paragraph:
                parts = []
                for piece in pieces:
                    if isinstance(piece, str):
                        parts.append(piece)  # clause separator
                    elif not piece.translate:
                        parts.append(piece.source)  # user's own Telugu / symbols
                    else:
                        te = postprocess(piece, results[id(piece)])
                        parts.append(to_casual(te, piece.model_input) if tone == "casual" else te)
                sentences.append("".join(parts))
            lines.append(" ".join(sentences))
        return "\n".join(lines)
