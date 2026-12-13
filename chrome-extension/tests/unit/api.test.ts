// The API client against the shared fixtures (shared/test-data/api-fixtures),
// the same cases the Windows and Android clients must handle.
import { describe, expect, it, vi } from "vitest";
import { health, translate } from "../../src/services/api";

interface Fixture {
  status: number;
  headers?: Record<string, string>;
  body?: unknown;
  raw_body?: string;
  client_must: string;
}

const fixtures = import.meta.glob<Fixture>("../../../shared/test-data/api-fixtures/*.json", { eager: true, import: "default" });
const fixture = (name: string) => {
  const f = Object.entries(fixtures).find(([path]) => path.endsWith(`/${name}.json`));
  if (!f) throw new Error(`fixture ${name} missing`);
  return f[1];
};

function respond(f: Fixture): typeof fetch {
  return vi.fn(async () => {
    const body = f.raw_body ?? JSON.stringify(f.body);
    const headers = { "Content-Type": "application/json", ...(f.headers ?? {}) };
    return new Response(f.status === 204 ? null : body, { status: f.status, headers });
  }) as unknown as typeof fetch;
}

const URL_ = "http://127.0.0.1:8000";

describe("translate() with shared fixtures", () => {
  it("has all fixtures", () => {
    expect(Object.keys(fixtures).length).toBeGreaterThanOrEqual(15);
  });

  it("accepts a valid 'both' response", async () => {
    const r = await translate(URL_, { text: "Where are you going?" }, { fetchImpl: respond(fixture("translate_200_both")) });
    expect(r.ok && r.data.telugu).toBe("ఎక్కడికి వెళుతున్నావు?");
  });

  it("accepts roman-only when roman was requested, rejects it when both were requested", async () => {
    const f = fixture("translate_200_roman_only");
    expect((await translate(URL_, { text: "Thank you", output_format: "roman" }, { fetchImpl: respond(f) })).ok).toBe(true);
    const r = await translate(URL_, { text: "Thank you", output_format: "both" }, { fetchImpl: respond(f) });
    expect(r.ok).toBe(false);
    expect(!r.ok && r.error.kind).toBe("invalid_response");
  });

  it("keeps newlines and emoji untouched", async () => {
    const r = await translate(URL_, { text: "Hi!\nGreat job!! 🎉" }, { fetchImpl: respond(fixture("translate_200_multiline_emoji")) });
    expect(r.ok && r.data.telugu).toBe("హాయ్!\nగొప్ప పని!! 🎉");
  });

  it.each([
    ["error_422_validation", "validation", false, "text must not be empty"],
    ["error_413_too_large", "too_large", false, "Message too long"],
    ["error_429_rate_limited", "rate_limited", true, "Wait 10 s"],
    ["error_503_engine_unavailable", "unavailable", true, "starting or unavailable"],
    ["error_503_busy", "unavailable", true, "starting or unavailable"],
    ["error_401_unauthorized", "unauthorized", false, "Access key missing or wrong"],
    ["error_500_internal", "server", true, "went wrong"],
    ["invalid_502_html_proxy", "network", true, "Can't reach"],
    ["invalid_200_malformed_json", "invalid_response", true, "invalid response"],
    ["invalid_200_missing_fields", "invalid_response", true, "invalid response"],
    ["invalid_200_wrong_types", "invalid_response", true, "invalid response"],
    ["invalid_200_empty_body", "invalid_response", true, "invalid response"],
  ])("%s -> %s", async (name, kind, retryable, text) => {
    const r = await translate(URL_, { text: "Hi" }, { fetchImpl: respond(fixture(name)) });
    expect(r.ok).toBe(false);
    if (!r.ok) {
      expect(r.error.kind).toBe(kind);
      expect(r.error.retryable).toBe(retryable);
      expect(r.error.message.toLowerCase()).toContain(text.toLowerCase());
    }
  });

  it("422 shows the specific reason, cleaned up", async () => {
    const r = await translate(URL_, { text: "" }, { fetchImpl: respond(fixture("error_422_validation")) });
    expect(!r.ok && r.error.message).toBe("Text must not be empty");
  });
});

describe("network failures", () => {
  it("connection refused -> network, retryable", async () => {
    const fetchImpl = vi.fn(async () => { throw new TypeError("Failed to fetch"); }) as unknown as typeof fetch;
    const r = await translate(URL_, { text: "Hi" }, { fetchImpl });
    expect(!r.ok && r.error).toMatchObject({ kind: "network", retryable: true });
  });

  it("slow server -> timeout after the limit, request aborted", async () => {
    let signal: AbortSignal | undefined;
    const fetchImpl = vi.fn((_url: string, init: RequestInit) => {
      signal = init.signal ?? undefined;
      return new Promise<Response>((_, reject) =>
        init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))));
    }) as unknown as typeof fetch;
    const r = await translate(URL_, { text: "Hi" }, { fetchImpl, timeoutMs: 30 });
    expect(!r.ok && r.error.kind).toBe("timeout");
    expect(signal?.aborted).toBe(true);
  });

  it("does not retry automatically", async () => {
    const fetchImpl = respond(fixture("error_500_internal"));
    await translate(URL_, { text: "Hi" }, { fetchImpl });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });
});

describe("request shape", () => {
  it("POSTs JSON with defaults and only the submitted text", async () => {
    const fetchImpl = respond(fixture("translate_200_both"));
    await translate(`${URL_}/`, { text: "Where are you going?", tone: "formal" }, { fetchImpl });
    const [url, init] = (fetchImpl as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe(`${URL_}/api/v1/translate`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({
      text: "Where are you going?", target_language: "te", output_format: "both", tone: "formal",
    });
  });

  it("health() rejects a URL that isn't a TeluguConnect server", async () => {
    const r = await health(URL_, { fetchImpl: respond({ status: 200, body: { hello: "world" }, client_must: "" }) });
    expect(!r.ok && r.error.message).toContain("not a TeluguConnect server");
  });
});

describe("access key (Phase 8)", () => {
  const ok = () => respond(fixture("translate_200_both"));
  const sentHeaders = (f: typeof fetch) => ((f as unknown as ReturnType<typeof vi.fn>).mock.calls[0][1] as RequestInit).headers as Record<string, string>;

  it("is sent as a Bearer token on every call when set", async () => {
    const f = ok();
    await translate(URL_, { text: "Hi" }, { fetchImpl: f, accessKey: " tc_abcdefgh12345678 " });
    expect(sentHeaders(f).Authorization).toBe("Bearer tc_abcdefgh12345678");
    expect(sentHeaders(f)["Content-Type"]).toBe("application/json");
  });

  it("is not sent when empty", async () => {
    const f = ok();
    await translate(URL_, { text: "Hi" }, { fetchImpl: f });
    expect(sentHeaders(f).Authorization).toBeUndefined();
  });

  it("a malformed key is refused without any request", async () => {
    const f = ok();
    const r = await translate(URL_, { text: "Hi" }, { fetchImpl: f, accessKey: "bad key\r\nX-Evil: 1" });
    expect(!r.ok && r.error.kind).toBe("unauthorized");
    expect(f).not.toHaveBeenCalled();
  });
});
