# Phase 7 cross-client integration report

Run on 2026-12-12 · Windows 11, i5-1335U, CPU only · backend: IndicTrans2-200M + IndicXlit, `127.0.0.1:8000`.
Regenerate with `py integration\run_all.py --suites` (the fresh copy goes to `integration/results/report.md`).

## Platform test suites in the same run

| Platform | Result |
|---|---|
| Backend (pytest) | 67 passed, 14 skipped (model tests that need `RUN_MODEL_TESTS`) |
| Chrome extension (vitest) | 46 passed |
| Chrome extension (Playwright e2e, real extension in Chromium + live backend) | 9 passed |
| Windows app (pytest) | 61 passed, 3 skipped (live tests, need `RUN_LIVE=1`) |
| Android (JUnit + lint) | 24 passed, harness skipped in normal runs; lint 0 errors |

## Findings

1. **The three clients are consistent.** For every case they showed byte-identical Telugu and Roman text
   (equal to the backend's own response), and the same failure kind, message and Retry flag.
2. **Reliability paths behave the same everywhere.** Connection refused → network + Retry; 2 s timeout → timeout + Retry;
   every invalid response (empty, cut-off JSON, missing or wrong-typed fields, HTML proxy page) is rejected, never shown as a result.
3. **Response time is fine on this laptop.** The median is about 1–1.3 s per translation, and the slowest was 4.5 s
   (the long 5-sentence message). That is far inside the 15 s client timeout. Client overhead is negligible compared with model time.
4. **The backend has no rate limiting yet.** The 429 path was verified only with the shared fixture. This is planned for Phase 8.
5. **These quality points are for the native-speaker review (not judged here):**
   - "Hi" is left in Latin script inside the Telugu output (`Hi అమ్మ, …`).
   - Some Roman spellings look odd: `Hoy` (హాయ్), `berth day`, `eee raatri`.
   - "mother" became తల్లికి; అమ్మకి may be more natural in a chat.
   - "3 people" became ముగ్గురు. That is correct Telugu, so the numbers check accepts single digits written as words.

**35 / 35 cases passed** across Chrome extension, Windows app and Android keyboard (each through its own real API client).

## Cases

| Case | Category | Expected | Chrome | Windows | Android | Result |
|---|---|---|---|---|---|---|
| health-live | health | success | ok, 21 ms | ok, 21 ms | ok, 16 ms | PASS |
| health-not-teluguconnect | health | invalid_response | invalid_response, 9 ms | invalid_response, 3 ms | invalid_response, 3 ms | PASS |
| simple-greeting | simple | success | ok, 715 ms | ok, 677 ms | ok, 821 ms | PASS |
| simple-statement | simple | success | ok, 880 ms | ok, 1360 ms | ok, 1188 ms | PASS |
| casual-where | casual | success | ok, 1073 ms | ok, 1292 ms | ok, 1301 ms | PASS |
| casual-photos | casual | success | ok, 1274 ms | ok, 1525 ms | ok, 1539 ms | PASS |
| formal-where | formal | success | ok, 1365 ms | ok, 1159 ms | ok, 1221 ms | PASS |
| formal-report | formal | success | ok, 1289 ms | ok, 1545 ms | ok, 1664 ms | PASS |
| question-eat | question | success | ok, 862 ms | ok, 930 ms | ok, 960 ms | PASS |
| question-time | question | success | ok, 803 ms | ok, 1174 ms | ok, 1286 ms | PASS |
| long-message | long | success | ok, 3595 ms | ok, 4484 ms | ok, 4141 ms | PASS |
| punctuation | punctuation | success | ok, 1592 ms | ok, 1797 ms | ok, 1697 ms | PASS |
| numbers-dates | numbers | success | ok, 2074 ms | ok, 3374 ms | ok, 3028 ms | PASS |
| numbers-money | numbers | success | ok, 1014 ms | ok, 1474 ms | ok, 1647 ms | PASS |
| mixed-telugu | mixed | success | ok, 1036 ms | ok, 1053 ms | ok, 1329 ms | PASS |
| multiline-emoji | multiline | success | ok, 1076 ms | ok, 1420 ms | ok, 1377 ms | PASS |
| format-telugu-only | format | success | ok, 633 ms | ok, 832 ms | ok, 915 ms | PASS |
| format-roman-only | format | success | ok, 593 ms | ok, 781 ms | ok, 779 ms | PASS |
| empty-input | empty | validation | validation, 2 ms | validation, 4 ms | validation, 2 ms | PASS |
| whitespace-input | empty | validation | validation, 2 ms | validation, 15 ms | validation, 1 ms | PASS |
| too-many-chars | limits | validation | validation, 2 ms | validation, 5 ms | validation, 1 ms | PASS |
| body-too-large | limits | too_large | too_large, 2 ms | too_large, 3 ms | too_large, 1 ms | PASS |
| net-connection-refused | network | network | network, 3 ms | network, 2023 ms | network, 22 ms | PASS |
| net-timeout | network | timeout | timeout, 2008 ms | timeout, 2003 ms | timeout, 2015 ms | PASS |
| fx-413 | invalid | too_large | too_large, 17 ms | too_large, 4 ms | too_large, 6 ms | PASS |
| fx-422 | invalid | validation | validation, 12 ms | validation, 3 ms | validation, 5 ms | PASS |
| fx-429 | invalid | rate_limited | rate_limited, 4 ms | rate_limited, 16 ms | rate_limited, 19 ms | PASS |
| fx-500 | invalid | server | server, 6 ms | server, 3 ms | server, 4 ms | PASS |
| fx-503 | invalid | unavailable | unavailable, 6 ms | unavailable, 2 ms | unavailable, 4 ms | PASS |
| fx-200-empty | invalid | invalid_response | invalid_response, 5 ms | invalid_response, 4 ms | invalid_response, 2 ms | PASS |
| fx-200-malformed | invalid | invalid_response | invalid_response, 4 ms | invalid_response, 4 ms | invalid_response, 3 ms | PASS |
| fx-200-missing | invalid | invalid_response | invalid_response, 8 ms | invalid_response, 16 ms | invalid_response, 2 ms | PASS |
| fx-200-wrong-types | invalid | invalid_response | invalid_response, 6 ms | invalid_response, 25 ms | invalid_response, 3 ms | PASS |
| fx-502-html | invalid | network | network, 4 ms | network, 3 ms | network, 2 ms | PASS |
| fx-roman-when-both | invalid | invalid_response | invalid_response, 5 ms | invalid_response, 3 ms | invalid_response, 2 ms | PASS |

## Response time (live translations, ms)

`reference` is a direct HTTP call with no client code, for comparison. The backend runs on this PC's CPU.

| Caller | Requests | Median | p95 | Max |
|---|---|---|---|---|
| reference | 16 | 1120 | 2040 | 4394 |
| chrome | 16 | 1054 | 2074 | 3595 |
| windows | 16 | 1326 | 3374 | 4484 |
| android | 16 | 1315 | 3028 | 4141 |

## Output shown to the user (identical in all three clients)

Quality is judged by the native-speaker review (docs/evaluation.md), not by this report.

| Case | Tone | English | Telugu | Roman Telugu |
|---|---|---|---|---|
| simple-greeting | casual | Good morning | శుభోదయం | Subhodayam |
| simple-statement | casual | I am going home. | నేను ఇంటికి వెళ్తున్నాను. | Neenu intiki veltunnaanu. |
| casual-where | casual | Where are you going? | ఎక్కడికి వెళుతున్నావు? | Ekkadiki velutunnavu? |
| casual-photos | casual | Send me the photos from yesterday. | నిన్నటి ఫోటోలు నాకు పంపు. | Ninnati photolu naaku pampu. |
| formal-where | formal | Where are you going? | ఎక్కడికి వెళుతున్నారు? | Ekkadiki velutunnaaru? |
| formal-report | formal | Please send me the report by tomorrow. | దయచేసి రేపటికి నాకు నివేదిక పంపండి. | Dayachesi repatiki naaku nivedika pampandi. |
| question-eat | casual | Did you eat? | తిన్నావా? | Tinnava? |
| question-time | casual | What time does the movie start? | సినిమా ఎప్పుడు మొదలవుతుంది? | Cinema eppudu modalavutundi? |
| long-message | casual | Hi, I reached the station a little late because of the traffic. The train is also delayed by one hour, so I will reach home only after dinner. Please do not wait for me. Tell mother that I bought the medicines she asked for. I will call you once I board the train. | హాయ్, ట్రాఫిక్ కారణంగా నేను స్టేషన్కు కొంచెం ఆలస్యంగా చేరుకున్నాను. రైలు కూడా ఒక గంట ఆలస్యమైంది, కాబట్టి నేను భోజనం చేసిన తర్వాతే ఇంటికి చేరుకుంటాను. దయచేసి నా కోసం వేచి ఉండకు. ఆమె అడిగిన మందులు నేను కొన్నానని తల్లికి చెప్పు. నేను రైలు ఎక్కిన తర్వాత నీకు ఫోన్ చేస్తాను. | Hoy, traaphik kaaranamga neenu stationku konchem aalasyamga cherukunnanu. Railu kooda oka ganta aalasyamaindi, kabatti neenu bhojanam chesina tarwate intiki cherukuntaanu. Dayachesi naa kosam vechi undaku. Aame adigina mandulu neenu konnanani talliki cheppu. Neenu railu ekkina tarvaata neeku phone chestaanu. |
| punctuation | casual | Wait... really?! That's great, thanks! | వేచి ఉండు... నిజమేనా?! ఇది చాలా బాగుంది, ధన్యవాదాలు! | Vechi undu... Nijamena?! Idhi chaalaa baagundi, dhanyavaadaalu! |
| numbers-dates | casual | Meet me at 5 pm on 12 March, bring 2 tickets. | మార్చి 12న సాయంత్రం 5 గంటలకు నన్ను కలవు, 2 టిక్కెట్లు తీసుకురు. | Marchi 12naa saayantram 5 gantalaku nannu kalavu, 2 tikketlu teesukuru. |
| numbers-money | casual | The bill is 1500 rupees for 3 people. | బిల్లు ముగ్గురు వ్యక్తులకు 1500 రూపాయలు. | Billu mugguru vyaktulaku 1500 roopaayalu. |
| mixed-telugu | casual | Hi అమ్మ, I will call you tonight. | Hi అమ్మ, ఈ రాత్రికి ఫోన్ చేస్తాను. | Hi amma, eee raatriki phone chestaanu. |
| multiline-emoji | casual | Happy birthday! 🎂<br>See you tonight. | హ్యాపీ బర్త్ డే! 🎂<br>ఈ రాత్రి కలుద్దాం. | Happy berth day! 🎂<br>Eee raatri kaluddam. |
| format-telugu-only | casual | Thank you | ధన్యవాదాలు | – |
| format-roman-only | casual | Thank you | – | Dhanyavaadaalu |
