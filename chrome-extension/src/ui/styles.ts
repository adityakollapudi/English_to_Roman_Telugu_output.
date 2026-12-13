// One stylesheet for popup, options and the WhatsApp panel (injected into a
// shadow root there, so WhatsApp's CSS cannot leak in and ours cannot leak out).
export const styles = `
:host, .tc-root {
  --tc-bg: #ffffff; --tc-fg: #1f2328; --tc-muted: #59636e; --tc-border: #d1d9e0;
  --tc-surface: #f6f8fa; --tc-accent: #4338ca; --tc-accent-fg: #ffffff; --tc-accent-soft: #eef0ff;
  --tc-error: #b42318; --tc-error-bg: #fef3f2; --tc-ok: #067647; --tc-warn: #b54708;
  --tc-radius: 10px;
  font-family: "Segoe UI", "Nirmala UI", system-ui, -apple-system, sans-serif;
  font-size: 14px; line-height: 1.45; color: var(--tc-fg);
}
@media (prefers-color-scheme: dark) {
  :host, .tc-root {
    --tc-bg: #1b1f24; --tc-fg: #e6edf3; --tc-muted: #9198a1; --tc-border: #3d444d;
    --tc-surface: #232930; --tc-accent: #818cf8; --tc-accent-fg: #11131a; --tc-accent-soft: #272b45;
    --tc-error: #ff8a80; --tc-error-bg: #3a1d1b; --tc-ok: #56d364; --tc-warn: #e3b341;
  }
}
.tc-root * { box-sizing: border-box; }
.tc-translator { display: flex; flex-direction: column; gap: 10px; }
.tc-row { display: flex; align-items: center; gap: 8px; }
.tc-spacer { flex: 1; }
.tc-label { font-size: 12px; font-weight: 600; color: var(--tc-muted); text-transform: uppercase; letter-spacing: .04em; }
.tc-textarea {
  width: 100%; min-height: 84px; max-height: 220px; resize: vertical; padding: 10px 12px;
  border: 1px solid var(--tc-border); border-radius: var(--tc-radius); background: var(--tc-bg); color: var(--tc-fg);
  font: inherit;
}
.tc-textarea:focus-visible, .tc-btn:focus-visible, .tc-seg button:focus-visible, .tc-input:focus-visible, .tc-select:focus-visible {
  outline: 2px solid var(--tc-accent); outline-offset: 1px;
}
.tc-count { font-size: 12px; color: var(--tc-muted); }
.tc-count.over { color: var(--tc-error); font-weight: 600; }
.tc-seg { display: inline-flex; border: 1px solid var(--tc-border); border-radius: 999px; overflow: hidden; }
.tc-seg button {
  border: 0; background: transparent; color: var(--tc-fg); font: inherit; font-size: 13px;
  padding: 5px 12px; min-height: 30px; cursor: pointer;
}
.tc-seg button[aria-pressed="true"] { background: var(--tc-accent); color: var(--tc-accent-fg); }
.tc-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 34px;
  padding: 6px 14px; border-radius: 8px; border: 1px solid var(--tc-border); background: var(--tc-bg);
  color: var(--tc-fg); font: inherit; font-weight: 600; cursor: pointer; white-space: nowrap; flex-shrink: 0;
}
.tc-btn:hover:not(:disabled) { background: var(--tc-surface); }
.tc-btn:disabled { opacity: .55; cursor: not-allowed; }
.tc-btn.primary { background: var(--tc-accent); border-color: var(--tc-accent); color: var(--tc-accent-fg); }
.tc-btn.primary:hover:not(:disabled) { filter: brightness(1.08); background: var(--tc-accent); }
.tc-btn.small { min-height: 28px; padding: 3px 10px; font-size: 12.5px; }
.tc-btn.link { border: 0; background: none; color: var(--tc-accent); padding: 0; min-height: 0; font-weight: 500; }
.tc-result { border: 1px solid var(--tc-border); border-radius: var(--tc-radius); background: var(--tc-surface); padding: 10px 12px; }
.tc-result-text { white-space: pre-wrap; word-break: break-word; margin: 4px 0 8px; font-size: 15.5px; user-select: text; }
.tc-result-text[lang="te"] { font-size: 17px; line-height: 1.6; }
.tc-error { border: 1px solid var(--tc-error); background: var(--tc-error-bg); color: var(--tc-error); border-radius: var(--tc-radius); padding: 8px 12px; }
.tc-note { font-size: 12.5px; color: var(--tc-muted); }
.tc-note.ok { color: var(--tc-ok); }
.tc-note.warn { color: var(--tc-warn); }
.tc-spinner { width: 14px; height: 14px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: tc-spin .8s linear infinite; }
@keyframes tc-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .tc-spinner { animation-duration: 2.4s; } }
.tc-skeleton { height: 18px; border-radius: 6px; background: linear-gradient(90deg, var(--tc-border), var(--tc-surface), var(--tc-border)); background-size: 200% 100%; animation: tc-shimmer 1.2s infinite; margin: 6px 0; }
@keyframes tc-shimmer { to { background-position: -200% 0; } }
.tc-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.tc-input, .tc-select {
  width: 100%; padding: 8px 10px; border: 1px solid var(--tc-border); border-radius: 8px;
  background: var(--tc-bg); color: var(--tc-fg); font: inherit;
}
.tc-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; background: var(--tc-muted); }
.tc-dot.ok { background: var(--tc-ok); } .tc-dot.bad { background: var(--tc-error); } .tc-dot.warn { background: var(--tc-warn); }
kbd { font: 11.5px ui-monospace, Consolas, monospace; border: 1px solid var(--tc-border); border-bottom-width: 2px; border-radius: 4px; padding: 0 4px; background: var(--tc-surface); }
`;
