// Background service worker: the only part of the extension that calls the backend.
//
// Privacy: message text passes through in memory only. Nothing is logged or stored.
import { health, serverSettings, translate } from "../services/api";
import type { BackgroundRequest, ContentCommand } from "../services/messaging";
import { loadAccessKey, loadSettings, originPattern } from "../services/settings";
import type { Result } from "../services/types";

const WHATSAPP_URL = "https://web.whatsapp.com/";

async function backendAllowed(url: string): Promise<boolean> {
  try {
    return await chrome.permissions.contains({ origins: [originPattern(url)] });
  } catch {
    return false;
  }
}

const noPermission: Result<never> = {
  ok: false,
  error: {
    kind: "network",
    message: "TeluguConnect has no permission to reach the server. Open Settings and save the server URL again.",
    retryable: false,
  },
};

export async function handle(msg: BackgroundRequest): Promise<Result<unknown>> {
  if (msg.type === "openOptions") {
    await chrome.runtime.openOptionsPage();
    return { ok: true, data: null };
  }
  const { backendUrl } = await loadSettings();
  if (!(await backendAllowed(backendUrl))) return noPermission;
  const opts = { accessKey: (await loadAccessKey()) || undefined };
  switch (msg.type) {
    case "translate":
      return translate(backendUrl, msg.payload, opts);
    case "health":
      return health(backendUrl, opts);
    case "serverSettings":
      return serverSettings(backendUrl, opts);
    default:
      return { ok: false, error: { kind: "server", message: "Unknown request.", retryable: false } };
  }
}

chrome.runtime.onMessage.addListener((msg: BackgroundRequest, sender, sendResponse) => {
  // Accept messages only from this extension's own pages and content scripts.
  if (sender.id !== chrome.runtime.id) return false;
  handle(msg).then(sendResponse, () =>
    sendResponse({ ok: false, error: { kind: "server", message: "Something went wrong.", retryable: true } }),
  );
  return true; // keep the channel open for the async response
});

chrome.commands.onCommand.addListener(async (command, tab) => {
  if (command !== "toggle-panel" || !tab?.id || !tab.url?.startsWith(WHATSAPP_URL)) return;
  const cmd: ContentCommand = { type: "togglePanel" };
  chrome.tabs.sendMessage(tab.id, cmd).catch(() => {
    /* content script not loaded yet (page still loading); ignore */
  });
});
