// WhatsApp adapter in jsdom. Real WhatsApp behaviour is checked manually
// (docs/chrome-extension.md) because its editor can only be tested when logged in.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { findComposeBox, insertIntoComposeBox, readDraft } from "../../src/content/whatsapp";

function whatsappPage(draftLines: string[] = []) {
  document.body.innerHTML = `
    <div id="main">
      <div class="messages"><span>secret chat message</span></div>
      <footer><div contenteditable="true" role="textbox" data-tab="10">${draftLines.map((l) => `<p>${l}</p>`).join("")}</div>
      <button aria-label="Send">send</button></footer>
    </div>`;
  const box = document.querySelector<HTMLElement>("footer [contenteditable]")!;
  // jsdom doesn't implement isContentEditable
  Object.defineProperty(box, "isContentEditable", { value: true });
  return box;
}

/** Minimal stand-in for WhatsApp's editor: handles paste events like Lexical does. */
function handlesPaste(box: HTMLElement) {
  box.addEventListener("paste", (e) => {
    const text = (e as ClipboardEvent).clipboardData!.getData("text/plain");
    e.preventDefault();
    box.append(...text.split("\n").map((line) => Object.assign(document.createElement("p"), { textContent: line })));
  });
}

class FakeDataTransfer {
  private data = new Map<string, string>();
  setData(type: string, value: string) { this.data.set(type, value); }
  getData(type: string) { return this.data.get(type) ?? ""; }
}
class FakeClipboardEvent extends Event {
  clipboardData: FakeDataTransfer;
  constructor(type: string, init: EventInit & { clipboardData: FakeDataTransfer }) {
    super(type, init);
    this.clipboardData = init.clipboardData;
  }
}

let keydowns: KeyboardEvent[] = [];
let sendClicks = 0;
const onKey = (e: Event) => keydowns.push(e as KeyboardEvent);
const onClick = (e: Event) => { if ((e.target as HTMLElement).getAttribute?.("aria-label") === "Send") sendClicks++; };

beforeEach(() => {
  vi.stubGlobal("DataTransfer", FakeDataTransfer);
  vi.stubGlobal("ClipboardEvent", FakeClipboardEvent);
  keydowns = [];
  sendClicks = 0;
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("click", onClick, true);
});
afterEach(() => {
  vi.unstubAllGlobals();
  document.removeEventListener("keydown", onKey, true);
  document.removeEventListener("click", onClick, true);
  // @ts-expect-error cleanup of the test stub
  delete document.execCommand;
});

describe("findComposeBox / readDraft", () => {
  it("finds the message box and reads only it, line by line", () => {
    whatsappPage(["Hi there", "see you at 7"]);
    expect(findComposeBox()).not.toBeNull();
    expect(readDraft()).toBe("Hi there\nsee you at 7");
    expect(readDraft()).not.toContain("secret chat message");
  });

  it("returns null when no chat is open", () => {
    document.body.innerHTML = "<div id='side'></div>";
    expect(findComposeBox()).toBeNull();
    expect(readDraft()).toBeNull();
  });
});

describe("insertIntoComposeBox", () => {
  it("inserts via paste (WhatsApp's editor path), multi-line kept", async () => {
    const box = whatsappPage();
    handlesPaste(box);
    const exec = vi.fn(() => true);
    document.execCommand = exec;
    const r = await insertIntoComposeBox("నమస్తే\nఎలా ఉన్నావు?");
    expect(r).toEqual({ ok: true, method: "paste" });
    expect(readDraft()).toBe("నమస్తే\nఎలా ఉన్నావు?");
    expect(exec).not.toHaveBeenCalled(); // no double insertion
  });

  it("adds a space after an existing draft", async () => {
    const box = whatsappPage(["Hi"]);
    handlesPaste(box);
    await insertIntoComposeBox("నమస్తే");
    expect(box.textContent).toBe("Hi నమస్తే");
  });

  it("falls back to execCommand when paste is ignored", async () => {
    const box = whatsappPage();
    document.execCommand = vi.fn((_cmd: string, _ui?: boolean, value?: string) => {
      box.append(value!);
      return true;
    });
    const r = await insertIntoComposeBox("నమస్తే");
    expect(r).toEqual({ ok: true, method: "execCommand" });
    expect(box.textContent).toBe("నమస్తే");
  });

  it("falls back to the clipboard when nothing else works", async () => {
    whatsappPage();
    const clipboard = { writeText: vi.fn(async () => undefined) };
    const r = await insertIntoComposeBox("నమస్తే", { clipboard });
    expect(r).toMatchObject({ ok: false, reason: "clipboard" });
    expect(clipboard.writeText).toHaveBeenCalledWith("నమస్తే");
  });

  it("tells the user to open a chat when there is no message box", async () => {
    document.body.innerHTML = "<div id='side'></div>";
    expect(await insertIntoComposeBox("x")).toMatchObject({ ok: false, reason: "no_chat" });
  });

  it("NEVER sends: no Enter key, no Send click", async () => {
    const box = whatsappPage();
    handlesPaste(box);
    await insertIntoComposeBox("నమస్తే\nbye");
    expect(keydowns).toHaveLength(0);
    expect(sendClicks).toBe(0);
  });
});
