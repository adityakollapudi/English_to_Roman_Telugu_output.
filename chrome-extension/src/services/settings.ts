// User settings, stored in chrome.storage.sync. Only preferences are stored:
// never message text or translation history.
import type { InsertChoice, Tone } from "./types";

export interface Settings {
  backendUrl: string;
  tone: Tone;
  insertChoice: InsertChoice;   // which output the "Insert" button uses by default
  showOnWhatsApp: boolean;      // show the తె button on WhatsApp Web
}

// Release builds bake in the production server (scripts/package.mjs sets VITE_DEFAULT_BACKEND_URL).
export const DEFAULT_SETTINGS: Settings = {
  backendUrl: import.meta.env.VITE_DEFAULT_BACKEND_URL || "http://127.0.0.1:8000",
  tone: "casual",
  insertChoice: "telugu",
  showOnWhatsApp: true,
};

const LOCAL_HOSTS = /^(localhost|127\.0\.0\.1|\[::1\]|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|[\w-]+\.local)$/i;

export type UrlCheck = { ok: true; url: string; insecureLocal: boolean } | { ok: false; reason: string };

/** Plain HTTP is accepted only for local/LAN development servers. */
export function normalizeBackendUrl(input: string): UrlCheck {
  let url: URL;
  try {
    url = new URL(input.trim());
  } catch {
    return { ok: false, reason: "Enter a full URL, e.g. https://api.example.com" };
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    return { ok: false, reason: "The URL must start with https://" };
  }
  if (url.username || url.password || url.search || url.hash) {
    return { ok: false, reason: "Remove credentials, ? or # from the URL." };
  }
  const local = LOCAL_HOSTS.test(url.hostname);
  if (url.protocol === "http:" && !local) {
    return { ok: false, reason: "Use https:// (plain http is only allowed for local development servers)." };
  }
  return { ok: true, url: `${url.origin}${url.pathname}`.replace(/\/+$/, ""), insecureLocal: url.protocol === "http:" };
}

/** The host-permission pattern Chrome needs to call this backend. */
export function originPattern(backendUrl: string): string {
  return `${new URL(backendUrl).origin}/*`;
}

type SyncArea = Pick<chrome.storage.StorageArea, "get" | "set">;

export async function loadSettings(area: SyncArea = chrome.storage.sync): Promise<Settings> {
  const stored = (await area.get(DEFAULT_SETTINGS)) as Partial<Settings>;
  return { ...DEFAULT_SETTINGS, ...stored };
}

export async function saveSettings(patch: Partial<Settings>, area: SyncArea = chrome.storage.sync): Promise<void> {
  await area.set(patch);
}

// The optional access key lives in chrome.storage.local: on this computer only, never synced
// to the Google account, never built into the extension.
type LocalArea = Pick<chrome.storage.StorageArea, "get" | "set" | "remove">;

export async function loadAccessKey(area: LocalArea = chrome.storage.local): Promise<string> {
  const { accessKey } = (await area.get({ accessKey: "" })) as { accessKey: string };
  return accessKey;
}

export async function saveAccessKey(key: string, area: LocalArea = chrome.storage.local): Promise<void> {
  if (key) await area.set({ accessKey: key });
  else await area.remove("accessKey");
}
