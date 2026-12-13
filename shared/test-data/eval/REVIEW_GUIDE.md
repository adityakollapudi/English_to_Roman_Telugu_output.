# TeluguConnect – Native-speaker review guide

Thank you for helping! You will rate machine translations of short chat messages
(English → Telugu) and their Roman-Telugu spelling. It takes about 30–40 minutes for
the 71 messages.

## What you receive
`review.csv` from an evaluation run (e.g. `runs/v1-fixed/review.csv`). Open it in
Excel or Google Sheets. Telugu displays correctly in both. Make a copy named
`review_<yourname>.csv` and fill in only the empty columns. Save as **CSV UTF-8**.

| Column | What to enter |
|---|---|
| `adequacy_1to5` | Does the Telugu mean the same as the English? |
| `fluency_1to5` | Does it sound like something a Telugu speaker would write in a chat? |
| `tone_ok_yes_no` | `yes` if the register matches the `tone` column (see below), else `no` |
| `roman_readable_1to5` | Could a Telugu speaker read the Roman spelling easily on WhatsApp? |
| `corrected_telugu` | Only if adequacy or fluency < 5: how *you* would write it. Leave empty if perfect. |
| `corrected_roman` | Only if the Roman spelling is awkward: how you would type it (e.g. `Nenu` not `Neenu`). |
| `reviewer` | Your name or initials |
| `comment` | Anything else (wrong word, unnatural, offensive, etc.) |

### Scales
**Adequacy**: 5 = all meaning kept · 4 = tiny loss · 3 = main meaning kept, details wrong · 2 = mostly wrong · 1 = wrong/unrelated

**Fluency**: 5 = natural, how people text · 4 = correct but a bit bookish · 3 = understandable, clearly machine-like · 2 = awkward/ungrammatical · 1 = not Telugu

**Roman readable**: 5 = exactly how people type it · 4 = easy · 3 = readable with effort · 2 = confusing · 1 = unreadable

### Tone
- `casual` = how you text a friend or sibling: నువ్వు, familiar verbs (వస్తావా?, రా, పంపు).
- `formal` = respectful: మీరు, respectful verbs (వస్తారా?, రండి, పంపండి).
Sentences about other people (he / she / they / Dr. Rao) should keep their normal
form in both tones.

### Please do not
- judge the English (some inputs are deliberately messy: `u r late`, `btw`, emoji),
- change the English, id or tone columns.

`auto_issues` shows problems an automatic check already found; you may ignore it.

## Afterwards
Send the CSV back. The team runs
`python backend/scripts/score_review.py shared/test-data/eval/runs/<run>/review_*.csv`
to compute the results.
