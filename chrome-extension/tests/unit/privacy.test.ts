// Static guards for the privacy rules. They fail the build if code is added that
// watches the page, sends messages, logs text, stores history, or widens permissions.
import { describe, expect, it } from "vitest";
import manifest from "../../public/manifest.json";

const sources = import.meta.glob<string>("../../src/**/*.{ts,tsx}", { eager: true, query: "?raw", import: "default" });
const content = Object.entries(sources).filter(([p]) => p.includes("/content/"));
const all = Object.entries(sources);

describe("privacy rules", () => {
  it("content script does not observe the page or listen to WhatsApp typing", () => {
    for (const [path, src] of content) {
      expect(src, path).not.toMatch(/MutationObserver/);
      expect(src, path).not.toMatch(/document\.addEventListener|window\.addEventListener/);
      expect(src, path).not.toMatch(/setInterval/);
    }
  });

  it("nothing simulates Enter or clicks Send", () => {
    for (const [path, src] of all) {
      expect(src, path).not.toMatch(/new KeyboardEvent/);
      expect(src, path).not.toMatch(/\.click\(\)/);
      expect(src, path).not.toMatch(/aria-label="Send"|data-icon="send"/);
    }
  });

  it("no logging of message text and no history storage", () => {
    for (const [path, src] of all) {
      expect(src, path).not.toMatch(/console\.(log|info|debug)/);
      expect(src, path).not.toMatch(/localStorage|indexedDB/);
      // chrome.storage.local only for the access key, in the settings module (Phase 8).
      if (!path.endsWith("services/settings.ts")) expect(src, path).not.toMatch(/chrome\.storage\.local/);
    }
  });

  it("the only thing kept in local storage is the access key", () => {
    const [, settings] = all.find(([p]) => p.endsWith("services/settings.ts"))!;
    const localUse = settings.slice(settings.indexOf("chrome.storage.local"));
    const keys = [...localUse.matchAll(/area\.(?:get|set|remove)\(\{?\s*"?(\w+)/g)].map((m) => m[1]);
    expect(new Set(keys)).toEqual(new Set(["accessKey"]));
  });

  it("only the settings module writes to storage", () => {
    for (const [path, src] of all) {
      if (!path.endsWith("services/settings.ts")) expect(src, path).not.toMatch(/storage\.sync\.set|\.set\(/);
    }
  });

  it("manifest asks for the minimum", () => {
    expect(manifest.permissions).toEqual(["storage"]);
    expect(manifest.content_scripts.map((c) => c.matches).flat()).toEqual(["https://web.whatsapp.com/*"]);
    expect(manifest.host_permissions.every((h: string) => /^http:\/\/(127\.0\.0\.1|localhost):8000\/\*$/.test(h))).toBe(true);
    expect(JSON.stringify(manifest)).not.toMatch(/"tabs"|"scripting"|"clipboardRead"|"webRequest"|<all_urls>/);
  });
});
