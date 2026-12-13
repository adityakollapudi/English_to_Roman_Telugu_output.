import { describe, expect, it } from "vitest";
import { DEFAULT_SETTINGS, loadSettings, normalizeBackendUrl, originPattern, saveSettings } from "../../src/services/settings";

describe("normalizeBackendUrl", () => {
  it.each([
    ["http://127.0.0.1:8000", "http://127.0.0.1:8000", true],
    ["http://localhost:8000/", "http://localhost:8000", true],
    ["http://192.168.1.20:8000", "http://192.168.1.20:8000", true],
    ["https://api.example.com/", "https://api.example.com", false],
    ["  https://api.example.com/tc  ", "https://api.example.com/tc", false],
  ])("accepts %s", (input, url, insecureLocal) => {
    expect(normalizeBackendUrl(input)).toEqual({ ok: true, url, insecureLocal });
  });

  it.each([
    ["api.example.com", "full URL"],
    ["http://api.example.com", "https"],
    ["ftp://example.com", "https"],
    ["javascript:alert(1)", "https"],
    ["https://user:pw@api.example.com", "credentials"],
    ["https://api.example.com/?key=1", "credentials"],
  ])("rejects %s", (input, reason) => {
    const r = normalizeBackendUrl(input);
    expect(r.ok).toBe(false);
    expect(!r.ok && r.reason).toContain(reason);
  });

  it("builds the permission pattern from the origin only", () => {
    expect(originPattern("https://api.example.com/tc")).toBe("https://api.example.com/*");
  });
});

describe("storage", () => {
  it("fills in defaults and saves only the given keys", async () => {
    const store: Record<string, unknown> = { tone: "formal" };
    const area = {
      get: async (defaults: object) => ({ ...defaults, ...store }),
      set: async (patch: object) => void Object.assign(store, patch),
    } as unknown as chrome.storage.StorageArea;
    expect(await loadSettings(area)).toEqual({ ...DEFAULT_SETTINGS, tone: "formal" });
    await saveSettings({ insertChoice: "roman" }, area);
    expect(store).toEqual({ tone: "formal", insertChoice: "roman" });
  });
});
