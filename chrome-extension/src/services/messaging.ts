// Messages between the UI (popup, WhatsApp panel) and the background worker.
// Only the background worker talks to the backend: the WhatsApp page never sees
// the backend URL and no CORS opening is needed on the server.
import type { Failure, HealthResponse, Result, ServerSettings, TranslateRequest, TranslateResponse } from "./types";

export type BackgroundRequest =
  | { type: "translate"; payload: TranslateRequest }
  | { type: "health" }
  | { type: "serverSettings" }
  | { type: "openOptions" };

export type BackgroundResponse<T extends BackgroundRequest["type"]> =
  T extends "translate" ? Result<TranslateResponse>
  : T extends "health" ? Result<HealthResponse>
  : T extends "serverSettings" ? Result<ServerSettings>
  : Result<null>;

/** Messages the background sends to the content script. */
export type ContentCommand = { type: "togglePanel" };

const extensionGone: Failure = {
  kind: "network",
  message: "TeluguConnect was updated. Reload this page.",
  retryable: false,
};

export async function sendToBackground<T extends BackgroundRequest>(msg: T): Promise<BackgroundResponse<T["type"]>> {
  try {
    const response = await chrome.runtime.sendMessage(msg);
    if (response === undefined) return { ok: false, error: extensionGone } as BackgroundResponse<T["type"]>;
    return response;
  } catch {
    // Happens after the extension is reloaded/updated while a WhatsApp tab stays open.
    return { ok: false, error: extensionGone } as BackgroundResponse<T["type"]>;
  }
}
