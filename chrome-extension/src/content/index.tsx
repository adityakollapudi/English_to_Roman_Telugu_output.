// Content script for https://web.whatsapp.com/ only.
// Adds a small తె button and a translator panel inside a shadow root,
// so WhatsApp's styles and scripts don't interfere with ours (and vice versa).
// It does nothing on its own: every action starts with a user click or shortcut.
import { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import type { ContentCommand } from "../services/messaging";
import { loadSettings } from "../services/settings";
import { styles } from "../ui/styles";
import { Panel } from "./Panel";

const HOST_ID = "teluguconnect-root";

const layout = `
  .tc-fab {
    position: fixed; right: 20px; bottom: 76px; z-index: 2147483000;
    width: 44px; height: 44px; border-radius: 50%; border: 0; cursor: pointer;
    background: var(--tc-accent); color: var(--tc-accent-fg); font: 600 18px "Nirmala UI", "Segoe UI", sans-serif;
    box-shadow: 0 2px 10px rgba(0,0,0,.25);
  }
  .tc-fab:focus-visible { outline: 3px solid var(--tc-accent-soft); outline-offset: 2px; }
  .tc-panel {
    position: fixed; right: 20px; bottom: 128px; z-index: 2147483000; width: 380px; max-width: calc(100vw - 40px);
    max-height: calc(100vh - 160px); overflow: auto; padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 10px;
    background: var(--tc-bg); border: 1px solid var(--tc-border); border-radius: 14px; box-shadow: 0 8px 30px rgba(0,0,0,.25);
  }
`;

function App({ initiallyVisible }: { initiallyVisible: boolean }) {
  const [open, setOpen] = useState(false);
  const [showButton, setShowButton] = useState(initiallyVisible);
  const close = useCallback(() => setOpen(false), []);

  useEffect(() => {
    const onMessage = (msg: ContentCommand, sender: chrome.runtime.MessageSender) => {
      if (sender.id === chrome.runtime.id && msg?.type === "togglePanel") setOpen((o) => !o);
    };
    const onStorage = (changes: Record<string, chrome.storage.StorageChange>, area: string) => {
      if (area === "sync" && "showOnWhatsApp" in changes) setShowButton(changes.showOnWhatsApp.newValue !== false);
    };
    chrome.runtime.onMessage.addListener(onMessage);
    chrome.storage.onChanged.addListener(onStorage);
    return () => {
      chrome.runtime.onMessage.removeListener(onMessage);
      chrome.storage.onChanged.removeListener(onStorage);
    };
  }, []);

  return (
    <div className="tc-root">
      {open && <Panel onClose={close} />}
      {showButton && (
        <button type="button" className="tc-fab" onClick={() => setOpen((o) => !o)}
          aria-expanded={open} aria-label="TeluguConnect: translate English to Telugu"
          title="Translate to Telugu (Alt+Shift+T)">
          తె
        </button>
      )}
    </div>
  );
}

async function mount() {
  if (document.getElementById(HOST_ID)) return; // already injected
  const host = document.createElement("div");
  host.id = HOST_ID;
  const shadow = host.attachShadow({ mode: "open" });
  const style = document.createElement("style");
  style.textContent = styles + layout;
  const root = document.createElement("div");
  // WhatsApp moves focus to its message box when it sees typing or pasting anywhere
  // on the page. Keep our panel's keyboard/clipboard events inside the shadow root.
  for (const type of ["keydown", "keypress", "keyup", "paste", "copy", "cut", "input"]) {
    root.addEventListener(type, (e) => e.stopPropagation());
  }
  shadow.append(style, root);
  document.documentElement.appendChild(host);
  const settings = await loadSettings();
  createRoot(root).render(<App initiallyVisible={settings.showOnWhatsApp} />);
}

mount();
