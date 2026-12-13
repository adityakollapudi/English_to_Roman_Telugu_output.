import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { health, serverSettings, validAccessKey } from "../services/api";
import {
  DEFAULT_SETTINGS, loadAccessKey, loadSettings, normalizeBackendUrl, originPattern, saveAccessKey, saveSettings,
  type Settings,
} from "../services/settings";
import { styles } from "../ui/styles";

const css = document.createElement("style");
css.textContent = styles + `
  body { margin: 0; background: var(--tc-bg); }
  .tc-options { max-width: 640px; margin: 0 auto; padding: 28px 24px 48px; display: flex; flex-direction: column; gap: 22px; }
  h1 { font-size: 22px; margin: 0; } h2 { font-size: 15px; margin: 0 0 8px; }
  section { display: flex; flex-direction: column; gap: 8px; }
  label.check { display: flex; gap: 8px; align-items: center; }
  ul { margin: 0; padding-left: 20px; } li { margin: 3px 0; }
`;
document.head.appendChild(css);

type Msg = { text: string; kind: "ok" | "warn" | "" } | null;

function Options() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [url, setUrl] = useState("");
  const [accessKey, setAccessKey] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState("");

  useEffect(() => {
    loadSettings().then((s) => {
      setSettings(s);
      setUrl(s.backendUrl);
    });
    loadAccessKey().then(setAccessKey);
  }, []);

  if (!settings) return null;

  async function update(patch: Partial<Settings>) {
    setSettings((s) => ({ ...s!, ...patch }));
    await saveSettings(patch);
    setSaved("Saved.");
    setTimeout(() => setSaved(""), 1500);
  }

  async function saveUrl() {
    const check = normalizeBackendUrl(url);
    if (!check.ok) {
      setMsg({ text: check.reason, kind: "warn" });
      return;
    }
    const key = accessKey.trim();
    if (key && !validAccessKey(key)) {
      setMsg({ text: "That access key doesn't look right. Paste it exactly as you received it.", kind: "warn" });
      return;
    }
    setBusy(true);
    setMsg(null);
    // Chrome asks the user to allow this one server (only if not already allowed).
    let granted = false;
    try {
      granted = await chrome.permissions.request({ origins: [originPattern(check.url)] });
    } catch {
      granted = false;
    }
    if (!granted) {
      setBusy(false);
      setMsg({ text: "Permission was not granted, so the extension can't reach this server.", kind: "warn" });
      return;
    }
    const r = await health(check.url);
    if (!r.ok) {
      setBusy(false);
      setMsg({ text: `Not saved: ${r.error.message}`, kind: "warn" });
      return;
    }
    if (r.data.auth_required && !key) {
      setBusy(false);
      setMsg({ text: "Not saved: this server needs an access key. Ask the server's owner for one.", kind: "warn" });
      return;
    }
    if (key) {
      // /api/v1/settings needs the key when the server requires one: proves the key works before saving it.
      const s = await serverSettings(check.url, { accessKey: key });
      if (!s.ok) {
        setBusy(false);
        setMsg({ text: `Not saved: ${s.error.message}`, kind: "warn" });
        return;
      }
    }
    setBusy(false);
    await update({ backendUrl: check.url });
    await saveAccessKey(key);
    setUrl(check.url);
    setMsg({
      text: `Connected (${r.data.status}, API ${r.data.version})` + (key && r.data.auth_required ? ", access key accepted." : ".") +
        (check.insecureLocal ? " Plain http is fine for a local server; use https in production." : ""),
      kind: r.data.status === "ok" ? "ok" : "warn",
    });
  }

  return (
    <main className="tc-root tc-options">
      <h1>TeluguConnect settings</h1>

      <section>
        <h2><label htmlFor="url">Translation server</label></h2>
        <div className="tc-row">
          <input id="url" className="tc-input" value={url} onChange={(e) => setUrl(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && saveUrl()} spellCheck={false} placeholder="https://…" />
          <button type="button" className="tc-btn primary" onClick={saveUrl} disabled={busy}>
            {busy ? "Testing…" : "Test & save"}
          </button>
        </div>
        <div className="tc-note">
          Default: <code>{DEFAULT_SETTINGS.backendUrl}</code>. Use https for any server that isn't on this computer or network.
        </div>
        <label className="tc-row" htmlFor="key">
          <span style={{ width: 170 }}>Access key (if required)</span>
          <input id="key" className="tc-input" type="password" value={accessKey} autoComplete="off"
            onChange={(e) => setAccessKey(e.target.value)} onKeyDown={(e) => e.key === "Enter" && saveUrl()}
            spellCheck={false} placeholder="Leave empty for an open server" />
        </label>
        {msg && <div className={`tc-note ${msg.kind}`} role="status">{msg.text}</div>}
      </section>

      <section>
        <h2>Defaults</h2>
        <label className="tc-row" htmlFor="tone">
          <span style={{ width: 170 }}>Tone</span>
          <select id="tone" className="tc-select" value={settings.tone}
            onChange={(e) => update({ tone: e.target.value as Settings["tone"] })}>
            <option value="casual">Casual: friends & family (నువ్వు)</option>
            <option value="formal">Formal: respectful (మీరు)</option>
          </select>
        </label>
        <label className="tc-row" htmlFor="insert">
          <span style={{ width: 170 }}>Main “Insert” button</span>
          <select id="insert" className="tc-select" value={settings.insertChoice}
            onChange={(e) => update({ insertChoice: e.target.value as Settings["insertChoice"] })}>
            <option value="telugu">Telugu script (తెలుగు)</option>
            <option value="roman">Roman Telugu (Telugu in English letters)</option>
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={settings.showOnWhatsApp}
            onChange={(e) => update({ showOnWhatsApp: e.target.checked })} />
          Show the తె button on WhatsApp Web
        </label>
        <div className="tc-note ok" aria-live="polite">{saved}</div>
      </section>

      <section>
        <h2>Privacy</h2>
        <ul className="tc-note">
          <li>Only text you submit with <b>Translate</b> is sent to the server you set above.</li>
          <li>The extension does not read your chats or watch what you type in WhatsApp. “Use WhatsApp draft” reads the message box once, only when you click it.</li>
          <li>Translations are put into the message box; <b>you</b> press Enter to send. Nothing is ever sent automatically.</li>
          <li>No translation history is stored. Only the settings on this page are saved (synced by Chrome). The access key stays on this computer and is never synced.</li>
        </ul>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<Options />);
