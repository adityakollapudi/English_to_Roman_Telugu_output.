"""Input normalisation shared by all endpoints."""

import re
import unicodedata

# Telugu Unicode block U+0C00–U+0C7F
_TELUGU_RE = re.compile(r"[ఀ-౿]")
_WS_RE = re.compile(r"[ \t\r\f\v]+")


def normalize_text(text: str) -> str:
    """NFC-normalise, drop control/format chars (keeping newlines and the
    zero-width joiners Telugu needs), collapse spaces, trim."""
    text = unicodedata.normalize("NFC", text)
    cleaned = []
    for ch in text:
        if ch == "\n" or ch in ("‌", "‍"):
            cleaned.append(ch)
        elif unicodedata.category(ch) in ("Cc", "Cf"):
            cleaned.append(" " if ch in "\t\r" else "")
        else:
            cleaned.append(ch)
    text = "".join(cleaned)
    lines = [_WS_RE.sub(" ", line).strip() for line in text.split("\n")]
    # collapse 3+ blank lines into one blank line
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return text.strip()


def has_meaningful_content(text: str) -> bool:
    """True if text contains at least one letter or digit (any script)."""
    return any(unicodedata.category(ch)[0] in ("L", "N") for ch in text)


def contains_telugu(text: str) -> bool:
    return bool(_TELUGU_RE.search(text))
