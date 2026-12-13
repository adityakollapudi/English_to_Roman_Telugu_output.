// HTTP client for the TeluguConnect backend. Pure functions (fetch is injected) so
// they run in the background worker and in unit tests alike.
//
// Rules (shared/test-data/api-fixtures/README.md):
//  - never return partial/invalid data as success
//  - no automatic retries (the UI offers Retry where it makes sense)
//  - 15 s timeout
import type {
  Failure, HealthResponse, OutputFormat, Result, ServerSettings, TranslateRequest, TranslateResponse,
} from "./types";

export const DEFAULT_TIMEOUT_MS = 15_000;

export interface ApiOptions {
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  accessKey?: string;   // sent as "Authorization: Bearer <key>" when the server requires one
}

/** Access keys are plain tokens; anything else (spaces, line breaks) is rejected before sending. */
export const validAccessKey = (key: string) => /^[A-Za-z0-9._~+\/=-]{8,200}$/.test(key);

const fail = (kind: Failure["kind"], message: string, retryable: boolean, retryAfterSeconds?: number): Result<never> => ({
  ok: false,
  error: { kind, message, retryable, ...(retryAfterSeconds ? { retryAfterSeconds } : {}) },
});

async function request(baseUrl: string, path: string, init: RequestInit, opts: ApiOptions): Promise<Result<unknown>> {
  const fetchImpl = opts.fetchImpl ?? fetch;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), opts.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const key = opts.accessKey?.trim();
  if (key && !validAccessKey(key)) {
    clearTimeout(timer);
    return fail("unauthorized", "Access key missing or wrong. Check Settings.", false);
  }
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
    ...(key ? { Authorization: `Bearer ${key}` } : {}),
  };
  let response: Response;
  try {
    response = await fetchImpl(baseUrl.replace(/\/+$/, "") + path, { ...init, headers, signal: controller.signal });
  } catch (err) {
    if ((err as Error)?.name === "AbortError") {
      return fail("timeout", "Translation timed out. Please try again.", true);
    }
    const offline = typeof navigator !== "undefined" && navigator.onLine === false;
    return fail("network", offline ? "You're offline." : "Can't reach the TeluguConnect server.", true);
  } finally {
    clearTimeout(timer);
  }

  let body: unknown = undefined;
  const text = await response.text().catch(() => "");
  const isJson = (response.headers.get("content-type") ?? "").includes("application/json");
  if (text && isJson) {
    try {
      body = JSON.parse(text);
    } catch {
      body = undefined;
    }
  }

  if (response.ok) {
    return body === undefined ? fail("invalid_response", "The server sent an invalid response.", true) : { ok: true, data: body };
  }

  const error = (body as { error?: { message?: string; details?: { message?: string }[] } } | undefined)?.error;
  switch (response.status) {
    case 422: {
      // Prefer the specific reason ("text must not be empty") over the generic message.
      const detail = error?.details?.[0]?.message?.replace(/^Value error,\s*/i, "");
      const text = detail || error?.message || "Please check your text.";
      return fail("validation", text.charAt(0).toUpperCase() + text.slice(1), false);
    }
    case 401:
      return fail("unauthorized", "Access key missing or wrong. Check Settings.", false);
    case 413:
      return fail("too_large", "Message too long.", false);
    case 429: {
      const after = Number(response.headers.get("retry-after")) || undefined;
      return fail("rate_limited", after ? `Too many requests. Wait ${after} s.` : "Too many requests. Wait a moment.", true, after);
    }
    case 503:
      return fail("unavailable", "Translator is starting or unavailable. Try again shortly.", true);
    default:
      return response.status >= 500
        ? fail(body === undefined ? "network" : "server",
            body === undefined ? "Can't reach the TeluguConnect server." : "Something went wrong on the server.", true)
        : fail("server", `Unexpected response (${response.status}).`, false);
  }
}

const isStrOrNull = (v: unknown) => v === null || typeof v === "string";

/** Accepts only a response that is usable for the requested output format. */
export function validateTranslateResponse(data: unknown, requested: OutputFormat): data is TranslateResponse {
  if (!data || typeof data !== "object") return false;
  const d = data as Record<string, unknown>;
  if (typeof d.original !== "string" || !isStrOrNull(d.telugu) || !isStrOrNull(d.roman_telugu)) return false;
  const needTe = requested !== "roman";
  const needRo = requested !== "telugu";
  if (needTe && !(typeof d.telugu === "string" && d.telugu.trim())) return false;
  if (needRo && !(typeof d.roman_telugu === "string" && d.roman_telugu.trim())) return false;
  return true;
}

export async function translate(baseUrl: string, req: TranslateRequest, opts: ApiOptions = {}): Promise<Result<TranslateResponse>> {
  const payload: TranslateRequest = { target_language: "te", output_format: "both", tone: "casual", ...req };
  const result = await request(baseUrl, "/api/v1/translate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }, opts);
  if (!result.ok) return result;
  if (!validateTranslateResponse(result.data, payload.output_format!)) {
    return fail("invalid_response", "The server sent an invalid response.", true);
  }
  return { ok: true, data: result.data };
}

export async function health(baseUrl: string, opts: ApiOptions = {}): Promise<Result<HealthResponse>> {
  const result = await request(baseUrl, "/health", { method: "GET" }, { timeoutMs: 5_000, ...opts });
  if (!result.ok) return result;
  const d = result.data as HealthResponse;
  if (!d || (d.status !== "ok" && d.status !== "degraded") || typeof d.engines !== "object") {
    return fail("invalid_response", "This URL is not a TeluguConnect server.", false);
  }
  return { ok: true, data: d };
}

export async function serverSettings(baseUrl: string, opts: ApiOptions = {}): Promise<Result<ServerSettings>> {
  const result = await request(baseUrl, "/api/v1/settings", { method: "GET" }, { timeoutMs: 5_000, ...opts });
  if (!result.ok) return result;
  const d = result.data as ServerSettings;
  if (!d?.limits || typeof d.limits.max_text_length !== "number") {
    return fail("invalid_response", "The server sent an invalid response.", false);
  }
  return { ok: true, data: d };
}
