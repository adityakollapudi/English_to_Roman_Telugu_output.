// WhatsApp Web adapter: the ONLY place that knows WhatsApp's DOM.
//
// What it touches, and when:
//  - findComposeBox(): locates the message box (no content read)
//  - readDraft(): reads the message box text, only when the user clicks "Use WhatsApp draft"
//  - insertIntoComposeBox(): puts text into the message box when the user clicks "Insert"
// It never reads chat messages, never observes typing, never presses Enter or clicks Send.

// WhatsApp changes its markup from time to time; keep several fallbacks, most specific first.
export const COMPOSE_SELECTORS = [
  '#main footer div[contenteditable="true"][role="textbox"]',
  '#main footer div[contenteditable="true"]',
  'footer div[contenteditable="true"][data-tab="10"]',
  'div[contenteditable="true"][data-tab="10"]',
];

export function findComposeBox(doc: Document = document): HTMLElement | null {
  for (const sel of COMPOSE_SELECTORS) {
    const el = doc.querySelector<HTMLElement>(sel);
    if (el && el.isContentEditable !== false) return el;
  }
  return null;
}

/** Text of the message box, with line breaks. Only called on an explicit click. */
export function readDraft(doc: Document = document): string | null {
  const box = findComposeBox(doc);
  if (!box) return null;
  // WhatsApp's editor (Lexical) renders one <p> per line.
  const paragraphs = box.querySelectorAll("p");
  const text = paragraphs.length
    ? Array.from(paragraphs, (p) => p.textContent ?? "").join("\n")
    : box.innerText ?? box.textContent ?? "";
  return text.replace(/ /g, " ").replace(/\n+$/, "");
}

export type InsertResult =
  | { ok: true; method: "paste" | "execCommand" }
  | { ok: false; reason: "no_chat" | "clipboard" | "failed"; message: string };

const settle = () => new Promise((r) => setTimeout(r, 60)); // let the editor re-render

const snapshot = (el: HTMLElement) => el.textContent ?? "";

function placeCaretAtEnd(el: HTMLElement) {
  el.focus();
  const sel = el.ownerDocument.getSelection();
  if (!sel) return;
  const range = el.ownerDocument.createRange();
  range.selectNodeContents(el);
  range.collapse(false);
  sel.removeAllRanges();
  sel.addRange(range);
}

function tryPaste(el: HTMLElement, text: string): boolean {
  try {
    const data = new DataTransfer();
    data.setData("text/plain", text);
    const event = new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true });
    el.dispatchEvent(event);
    return true;
  } catch {
    return false;
  }
}

function tryExecCommand(el: HTMLElement, text: string): boolean {
  const doc = el.ownerDocument as Document & { execCommand?: Document["execCommand"] };
  if (typeof doc.execCommand !== "function") return false;
  try {
    return doc.execCommand("insertText", false, text);
  } catch {
    return false;
  }
}

/**
 * Insert `text` at the end of the message box. Each method is tried only if the
 * previous one changed nothing, so text is never inserted twice. Never sends.
 */
export async function insertIntoComposeBox(
  text: string,
  opts: { doc?: Document; clipboard?: Pick<Clipboard, "writeText"> } = {},
): Promise<InsertResult> {
  const doc = opts.doc ?? document;
  const box = findComposeBox(doc);
  if (!box) return { ok: false, reason: "no_chat", message: "Open a chat in WhatsApp first, then click Insert." };

  // Add a space if the existing draft doesn't end with whitespace.
  const before = snapshot(box);
  const toInsert = before.trim() && !/\s$/.test(before) ? " " + text : text;

  placeCaretAtEnd(box);
  if (tryPaste(box, toInsert)) {
    await settle();
    if (snapshot(box) !== before) return { ok: true, method: "paste" };
  }

  placeCaretAtEnd(box);
  if (tryExecCommand(box, toInsert)) {
    await settle();
    if (snapshot(box) !== before) return { ok: true, method: "execCommand" };
  }

  try {
    await (opts.clipboard ?? navigator.clipboard).writeText(text);
    box.focus();
    return { ok: false, reason: "clipboard", message: "Copied. Click WhatsApp's message box and press Ctrl+V." };
  } catch {
    return { ok: false, reason: "failed", message: "Couldn't insert. Use Copy, then paste into WhatsApp." };
  }
}
