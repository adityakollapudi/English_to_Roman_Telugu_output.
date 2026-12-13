import { useEffect, useRef } from "react";
import { Translator } from "../ui/Translator";
import { insertIntoComposeBox, readDraft } from "./whatsapp";

export function Panel({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
      }
    };
    const el = ref.current;
    el?.addEventListener("keydown", onKey);
    return () => el?.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div ref={ref} className="tc-root tc-panel" role="dialog" aria-label="TeluguConnect translator">
      <header className="tc-row">
        <strong>TeluguConnect</strong>
        <span className="tc-note">English → తెలుగు</span>
        <span className="tc-spacer" />
        <button type="button" className="tc-btn small" onClick={onClose} aria-label="Close translator">✕</button>
      </header>
      <Translator
        autoFocus
        onUseDraft={() => readDraft()}
        onInsert={async (text) => {
          const r = await insertIntoComposeBox(text);
          return r.ok ? { ok: true, method: r.method } : { ok: false, message: r.message };
        }}
      />
    </div>
  );
}
