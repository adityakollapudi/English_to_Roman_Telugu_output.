// The translate form + results. Used by the popup and by the WhatsApp panel.
//
// Privacy: text is sent only when the user presses Translate (or Ctrl+Enter).
// Nothing is translated while typing, and nothing is stored.
import { useEffect, useRef, useState } from "react";
import { sendToBackground } from "../services/messaging";
import { DEFAULT_SETTINGS, loadSettings, saveSettings } from "../services/settings";
import type { Failure, InsertChoice, Tone, TranslateResponse } from "../services/types";

export type InsertOutcome = { ok: true; method: string } | { ok: false; message: string };

export interface TranslatorProps {
  /** Present in the WhatsApp panel: puts text into the message box (never sends). */
  onInsert?: (text: string) => Promise<InsertOutcome>;
  /** Present in the WhatsApp panel: reads the current draft, only when the user clicks. */
  onUseDraft?: () => string | null;
  autoFocus?: boolean;
}

const DEFAULT_MAX = 2000;

export function Translator({ onInsert, onUseDraft, autoFocus }: TranslatorProps) {
  const [text, setText] = useState("");
  const [tone, setTone] = useState<Tone>(DEFAULT_SETTINGS.tone);
  const [insertChoice, setInsertChoice] = useState<InsertChoice>(DEFAULT_SETTINGS.insertChoice);
  const [maxLength, setMaxLength] = useState(DEFAULT_MAX);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<TranslateResponse | null>(null);
  const [error, setError] = useState<Failure | null>(null);
  const [note, setNote] = useState<{ text: string; kind?: "ok" | "warn" } | null>(null);
  const requestId = useRef(0);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    loadSettings().then((s) => {
      setTone(s.tone);
      setInsertChoice(s.insertChoice);
    });
    sendToBackground({ type: "serverSettings" }).then((r) => {
      if (r.ok) setMaxLength(r.data.limits.max_text_length);
    });
  }, []);

  useEffect(() => {
    if (autoFocus) inputRef.current?.focus();
  }, [autoFocus]);

  const trimmed = text.trim();
  const tooLong = text.length > maxLength;
  const canTranslate = trimmed.length > 0 && !tooLong && !loading;

  async function doTranslate() {
    if (!canTranslate) return;
    const id = ++requestId.current;
    setLoading(true);
    setError(null);
    setNote(null);
    const r = await sendToBackground({ type: "translate", payload: { text: trimmed, tone, output_format: "both" } });
    if (id !== requestId.current) return; // a newer request superseded this one
    setLoading(false);
    if (r.ok) setResult(r.data);
    else {
      setResult(null);
      setError(r.error);
    }
  }

  function changeTone(next: Tone) {
    setTone(next);
    saveSettings({ tone: next });
    setResult(null); // the old result was for the other tone
  }

  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNote({ text: "Copied.", kind: "ok" });
    } catch {
      setNote({ text: "Couldn't copy. Select the text and press Ctrl+C.", kind: "warn" });
    }
  }

  async function insert(value: string, which: InsertChoice) {
    if (!onInsert) return;
    const outcome = await onInsert(value);
    if (outcome.ok) {
      setNote({ text: "Inserted into the message box. Review it, then press Enter in WhatsApp to send.", kind: "ok" });
      if (which !== insertChoice) {
        setInsertChoice(which);
        saveSettings({ insertChoice: which });
      }
    } else setNote({ text: outcome.message, kind: "warn" });
  }

  function useDraft() {
    const draft = onUseDraft?.();
    if (draft && draft.trim()) {
      setText(draft);
      setResult(null);
      inputRef.current?.focus();
    } else setNote({ text: "The WhatsApp message box is empty.", kind: "warn" });
  }

  const outputs: { key: InsertChoice; label: string; value: string | null; lang?: string }[] = [
    { key: "telugu", label: "Telugu", value: result?.telugu ?? null, lang: "te" },
    { key: "roman", label: "Roman Telugu", value: result?.roman_telugu ?? null },
  ];

  return (
    <div className="tc-translator">
      <div className="tc-row">
        <label className="tc-label" htmlFor="tc-input">English</label>
        <span className="tc-spacer" />
        {onUseDraft && (
          <button type="button" className="tc-btn link" onClick={useDraft} title="Copy the text you typed in WhatsApp's message box into this box">
            Use WhatsApp draft
          </button>
        )}
      </div>
      <textarea
        id="tc-input"
        ref={inputRef}
        className="tc-textarea"
        value={text}
        placeholder="Type your message in English…"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            doTranslate();
          }
          e.stopPropagation(); // keep WhatsApp's own shortcuts away from this box
        }}
        aria-describedby="tc-count"
        spellCheck
      />
      <div className="tc-row">
        <div className="tc-seg" role="group" aria-label="Tone">
          {(["casual", "formal"] as Tone[]).map((t) => (
            <button key={t} type="button" aria-pressed={tone === t} onClick={() => changeTone(t)}
              title={t === "casual" ? "Friends & family (నువ్వు)" : "Respectful (మీరు)"}>
              {t === "casual" ? "Casual" : "Formal"}
            </button>
          ))}
        </div>
        <span className="tc-spacer" />
        <span id="tc-count" className={`tc-count${tooLong ? " over" : ""}`}>
          {text.length}/{maxLength}
        </span>
        <button type="button" className="tc-btn primary" onClick={doTranslate} disabled={!canTranslate}
          title="Translate (Ctrl+Enter)">
          {loading ? <><span className="tc-spinner" aria-hidden="true" />Translating…</> : "Translate"}
        </button>
      </div>

      <div aria-live="polite">
        {error && (
          <div className="tc-error" role="alert">
            {error.message}{" "}
            {error.retryable && (
              <button type="button" className="tc-btn link" onClick={doTranslate}>Retry</button>
            )}
          </div>
        )}
        {loading && !result && (
          <div className="tc-result" aria-label="Translating">
            <div className="tc-skeleton" style={{ width: "80%" }} />
            <div className="tc-skeleton" style={{ width: "55%" }} />
          </div>
        )}
        {result && (
          <div className="tc-translator" style={{ opacity: loading ? 0.6 : 1 }}>
            {outputs.map((o) =>
              o.value ? (
                <section key={o.key} className="tc-result" aria-label={o.label}>
                  <div className="tc-label">{o.label}</div>
                  <div className="tc-result-text" lang={o.lang} data-testid={`result-${o.key}`}>{o.value}</div>
                  <div className="tc-row">
                    {onInsert && (
                      <button type="button" className={`tc-btn small${insertChoice === o.key ? " primary" : ""}`}
                        onClick={() => insert(o.value!, o.key)} data-testid={`insert-${o.key}`}>
                        Insert
                      </button>
                    )}
                    <button type="button" className={`tc-btn small${!onInsert && o.key === "telugu" ? " primary" : ""}`}
                      onClick={() => copy(o.value!)}>
                      Copy
                    </button>
                  </div>
                </section>
              ) : null,
            )}
          </div>
        )}
      </div>
      {note && <div className={`tc-note ${note.kind ?? ""}`} role="status">{note.text}</div>}
    </div>
  );
}
