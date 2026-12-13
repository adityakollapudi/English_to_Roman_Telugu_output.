import { createRoot } from "react-dom/client";
import { sendToBackground } from "../services/messaging";
import { ServerStatus, useServerStatus } from "../ui/ServerStatus";
import { styles } from "../ui/styles";
import { Translator } from "../ui/Translator";

const css = document.createElement("style");
css.textContent = styles + `
  body { margin: 0; width: 400px; background: var(--tc-bg); }
  .tc-popup { padding: 14px 16px 12px; display: flex; flex-direction: column; gap: 12px; background: var(--tc-bg); }
  h1 { font-size: 16px; margin: 0; }
  footer { border-top: 1px solid var(--tc-border); padding-top: 8px; }
`;
document.head.appendChild(css);

function Popup() {
  const [status, recheck] = useServerStatus();
  return (
    <div className="tc-root tc-popup">
      <header className="tc-row">
        <h1>TeluguConnect</h1>
        <span className="tc-spacer" />
        <ServerStatus status={status} onRetry={recheck} />
      </header>
      <Translator autoFocus />
      <footer className="tc-row tc-note">
        <span>On WhatsApp Web: click <b>తె</b> or press <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd></span>
        <span className="tc-spacer" />
        <button type="button" className="tc-btn link" onClick={() => sendToBackground({ type: "openOptions" })}>
          Settings
        </button>
      </footer>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Popup />);
