"""Casual-tone post-processing for Telugu output.

IndicTrans2 has no tone control. It answers in the respectful register: plural
second-person verbs (వెళుతున్నారు), often WITHOUT the pronoun మీరు (Telugu drops
subjects), and polite imperatives (రండి, పంపండి). For tone="casual" we apply a
small, conservative rule set, sentence by sentence, using the English source
sentence as a hint:

1. pronouns:  మీరు→నువ్వు, మీకు→నీకు, మీ→నీ, మిమ్మల్ని→నిన్ను …  (always)
2. final verb of a clause, respectful → familiar (‑ారు→‑ావు, ‑ారా→‑ావా, ‑గలరా→‑గలవా)
   only when the clause is about "you": it contains మీరు, or the English sentence
   says "you"/"your" AND the clause has no third-person plural pronoun
   (వారు / వాళ్ళు), because the same verb endings also mean "they".
3. polite imperatives (‑ండి) → familiar (రండి→రా, పంపండి→పంపు).

Anything else is left exactly as the model produced it. These rules MUST be
reviewed by native speakers in Phase 3.
"""

import re

_PRONOUNS = {
    "మీరు": "నువ్వు",
    "మీరే": "నువ్వే",
    "మీకు": "నీకు",
    "మిమ్మల్ని": "నిన్ను",
    "మీతో": "నీతో",
    "మీ": "నీ",
    "మీది": "నీది",
    "మీలో": "నీలో",
}

# Respectful plural -> familiar singular verb endings, longest first.
_VERB_ENDINGS = [
    ("గలరా", "గలవా"),  # చేయగలరా -> చేయగలవా
    ("గలరు", "గలవు"),
    ("ారా", "ావా"),    # వస్తారా -> వస్తావా
    ("ారు", "ావు"),    # వెళుతున్నారు -> వెళుతున్నావు
]

# Words ending in -ారు that are not verbs (never changed).
_NOT_VERBS = {"కారు", "వారు", "సారు", "బారు", "షికారు", "పేరు", "నీరు", "ఊరు"}

# Polite imperative -> familiar. Irregular forms first, then the regular ‑ండి -> ‑ు.
_IMPERATIVES = {
    "రండి": "రా",
    "చేయండి": "చెయ్యి",
    "ఇవ్వండి": "ఇవ్వు",
    "తీసుకోండి": "తీసుకో",
    "చూడండి": "చూడు",
    "ఉండండి": "ఉండు",
    "వెళ్ళండి": "వెళ్ళు",
    "వెళ్లండి": "వెళ్లు",
}

_THIRD_PLURAL = {"వారు", "వాళ్ళు", "వాళ్లు", "వీరు", "వీళ్ళు", "వాళ్ళకి", "వారికి"}
# "you" as the grammatical SUBJECT. "Dr. Rao will see you" must not match: there the
# Telugu ‑ారు ending is the respectful 3rd person (Rao), not "you".
_AUX = (r"are|were|will|would|can|could|do|did|does|have|has|had|should|shall|may|"
        r"might|must|need|wo|ca|r")  # wo/ca: won't, can't
_SUBJECT_VERBS = (r"am|are|were|will|would|can|could|do|did|have|had|should|shall|may|might|"
                  r"must|need|want|go|went|come|came|know|knew|think|thought|like|said|say|"
                  r"told|tell|got|get|ate|eat|feel|felt|look|looked|reach|reached|send|sent|"
                  r"call|called|forgot|forget|left|leave|saw|see|seem|make|made|take|took|"
                  r"remember|understand|understood|wanted|needed|already|also|just|never|still")
_YOU_EN = re.compile(
    rf"(\b(?:{_AUX})(?:n['’]?t)?\s+you\b)"           # are you / can't you
    rf"|(\byou(?:'re|'ll|'ve|'d|re|ll|ve)\b)"         # you're / you'll
    rf"|(\byou\s+(?:{_SUBJECT_VERBS})\b)"             # you are / you went
    rf"|(^\s*you\b)|([,;:]\s*you\b)",                 # sentence/clause-initial
    re.IGNORECASE,
)

_TELUGU_WORD = r"[ఀ-౿‌‍]+"
_CLAUSE_SPLIT = re.compile(r"([.?!,;:\n]+)")


def _swap_pronouns(clause: str) -> str:
    return re.sub(_TELUGU_WORD, lambda m: _PRONOUNS.get(m.group(0), m.group(0)), clause)


def _replace_last_word(clause: str, fn) -> str:
    words = list(re.finditer(_TELUGU_WORD, clause))
    if not words:
        return clause
    last = words[-1]
    return clause[: last.start()] + fn(last.group(0)) + clause[last.end():]


def _familiar_verb(word: str) -> str:
    if word in _NOT_VERBS:
        return word
    for old, new in _VERB_ENDINGS:
        if word.endswith(old):
            return word[: -len(old)] + new
    return word


def _familiar_imperative(word: str) -> str:
    if word in _IMPERATIVES:
        return _IMPERATIVES[word]
    if word.endswith("ండి") and len(word) > 3:
        return word[:-3] + "ు"  # పంపండి -> పంపు
    return word


def to_casual(telugu: str, english: str | None = None) -> str:
    """Convert one translated sentence (or paragraph) to the familiar register.

    `english` is the source sentence; it lets us recognise "you" sentences
    where the model dropped the pronoun.
    """
    english_says_you = bool(english and _YOU_EN.search(english))
    out = []
    for part in _CLAUSE_SPLIT.split(telugu):
        if not part or _CLAUSE_SPLIT.fullmatch(part):
            out.append(part)
            continue
        words = set(re.findall(_TELUGU_WORD, part))
        about_you = "మీరు" in words or (english_says_you and not (words & _THIRD_PLURAL))
        if about_you:
            part = _replace_last_word(part, _familiar_verb)
        part = _replace_last_word(part, _familiar_imperative)
        out.append(_swap_pronouns(part))
    return "".join(out)
