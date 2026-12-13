"""Pre- and post-processing around the translation model for chat messages.

IndicTrans2 is trained on clean English sentences. Chat messages contain things
it handles badly, found in Phase 3 evaluation:

* Telugu already typed by the user  -> the model "translates" it and can invent
  meaning (నేను వస్తాను -> "I love you"). Telugu segments are kept verbatim.
* chat abbreviations (btw, u, pls)  -> spelled out letter by letter. Expanded first.
* emoji                             -> dropped or replaced by invented words.
                                       Removed before, re-attached after.
* repeated punctuation (!!, ???)    -> collapsed. Restored from the source.
* times 7:30                        -> rewritten as 7.30. Restored.
* currency ₹500                     -> spaced as ₹ 500. Restored.
"""

import re
from dataclasses import dataclass, field

TELUGU_RE = re.compile(r"[ఀ-౿]")
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF☀-➿⬀-⯿️\U0001F3FB-\U0001F3FF]+"
)
_CLAUSE_SPLIT = re.compile(r"(\s*[,;]\s*)")
_TRAILING_PUNCT = re.compile(r"[.!?…]+$")
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_CURRENCY = "₹$€£"

# Conservative: only tokens that are unambiguous in chat. Whole words, any case.
CHAT_ABBREVIATIONS = {
    "u": "you", "r": "are", "ur": "your", "pls": "please", "plz": "please",
    "thx": "thanks", "thnx": "thanks", "tnx": "thanks", "ty": "thank you",
    "tmrw": "tomorrow", "tmr": "tomorrow", "tmrrw": "tomorrow", "2mrw": "tomorrow",
    # "by the way" is rendered word for word (మార్గం ద్వారా), so use "also".
    "btw": "also", "msg": "message", "ppl": "people", "b4": "before",
    "gr8": "great", "idk": "I don't know", "bday": "birthday", "coz": "because",
    "cuz": "because", "bcoz": "because", "bcz": "because", "wanna": "want to",
    "gonna": "going to", "np": "no problem", "hru": "how are you",
    "wru": "where are you", "abt": "about", "pic": "picture", "pics": "pictures",
    "ofc": "of course", "rn": "right now", "nvm": "never mind", "imo": "in my opinion",
    "omw": "on my way", "brb": "be right back", "gm": "good morning", "gn": "good night",
}
_ABBR_RE = re.compile(r"\b(" + "|".join(map(re.escape, CHAT_ABBREVIATIONS)) + r")\b", re.IGNORECASE)


def has_telugu(text: str) -> bool:
    return bool(TELUGU_RE.search(text))


def expand_abbreviations(text: str) -> str:
    return _ABBR_RE.sub(lambda m: CHAT_ABBREVIATIONS[m.group(0).lower()], text)


@dataclass
class Piece:
    """A part of a sentence: either sent to the model or kept as typed."""

    source: str
    translate: bool
    model_input: str = ""
    emoji: list[str] = field(default_factory=list)


_EMOJI_CHARS = "\U0001F000-\U0001FAFF☀-➿⬀-⯿️\U0001F3FB-\U0001F3FF"
# An emoji run with text after it (trailing emoji are handled by _prepare/postprocess).
_INNER_EMOJI = re.compile(f"(\\s*[{_EMOJI_CHARS}]+\\s*)(?=[^\\s{_EMOJI_CHARS}])")


def split_pieces(sentence: str) -> list[Piece | str]:
    """Split a sentence into pieces for the model.

    * emoji inside a sentence act as separators and stay where they are
      ("Happy birthday 🎂 have a great day" = two pieces); removing them made the
      model loop ("హ్యాపీ బర్త్ డే హ్యాపీ బర్త్ డే ...")
    * clauses that already contain Telugu are kept as typed
    * pieces without letters (numbers, symbols) are kept as typed
    Separators are returned as plain strings.
    """
    out: list[Piece | str] = []
    for index, segment in enumerate(_INNER_EMOJI.split(sentence)):
        if not segment:
            continue
        if index % 2 == 1:  # re.split puts the captured separators at odd indices
            out.append(segment)
        elif not has_telugu(segment):
            out.append(_prepare(segment))
        else:
            for part in _CLAUSE_SPLIT.split(segment):
                if not part:
                    continue
                if _CLAUSE_SPLIT.fullmatch(part):
                    out.append(part)
                elif has_telugu(part):
                    out.append(Piece(source=part, translate=False))
                else:
                    out.append(_prepare(part))
    return out


def _prepare(source: str) -> Piece:
    emoji = EMOJI_RE.findall(source)
    text = EMOJI_RE.sub(" ", source)
    text = expand_abbreviations(" ".join(text.split()))
    has_letters = any(ch.isalpha() for ch in text)
    return Piece(source=source, translate=has_letters, model_input=text, emoji=emoji)


def postprocess(piece: Piece, telugu: str) -> str:
    """Repair a model output using its source piece."""
    src = EMOJI_RE.sub("", piece.source).strip()
    out = telugu.strip()

    # Repeated end punctuation the model collapsed (!! -> !, ??? -> ?).
    src_trail = _TRAILING_PUNCT.search(src)
    out_trail = _TRAILING_PUNCT.search(out)
    if src_trail and out_trail and len(src_trail.group(0)) > 1:
        out = out[: out_trail.start()] + src_trail.group(0)
    # A full stop the user didn't type.
    elif out.endswith(".") and not src_trail:
        out = out[:-1].rstrip()

    # Times: 7:30 -> 7.30 by the model; put the colon back.
    for h, m in _TIME.findall(src):
        out = re.sub(rf"\b{h}\.{m}\b", f"{h}:{m}", out)

    # Currency: ₹500 -> ₹ 500 by the model.
    for sym in _CURRENCY:
        if re.search(re.escape(sym) + r"\d", src):
            out = re.sub(re.escape(sym) + r"\s+(\d)", sym + r"\1", out)

    if piece.emoji:
        out = f"{out} {''.join(piece.emoji)}" if out else "".join(piece.emoji)
    return out
