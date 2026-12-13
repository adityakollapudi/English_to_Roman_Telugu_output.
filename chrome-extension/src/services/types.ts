// API contract types: mirror shared/api-contracts/openapi.json (backend v1).

export type Tone = "casual" | "formal";
export type OutputFormat = "telugu" | "roman" | "both";
export type InsertChoice = "telugu" | "roman";

export interface TranslateRequest {
  text: string;
  target_language?: "te";
  output_format?: OutputFormat;
  tone?: Tone;
}

export interface TranslateResponse {
  original: string;
  telugu: string | null;
  roman_telugu: string | null;
  tone: Tone;
  output_format: OutputFormat;
  engine?: { translation?: string | null; transliteration?: string | null };
}

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  engines: Record<string, { name: string; ready: boolean }>;
  auth_required?: boolean;   // server needs an access key (Phase 8)
}

export interface ServerSettings {
  limits: { max_text_length: number; max_request_bytes: number };
  defaults: { tone: Tone; output_format: OutputFormat };
}

/** Everything that can go wrong, already mapped to what the user should see. */
export type FailureKind =
  | "validation"      // 422: user input problem
  | "unauthorized"    // 401: access key missing or wrong
  | "too_large"       // 413
  | "rate_limited"    // 429
  | "unavailable"     // 503: model loading / not ready
  | "server"          // other 5xx
  | "invalid_response"// 200 but unusable body, or non-JSON
  | "timeout"
  | "network";        // server unreachable / offline / bad URL

export interface Failure {
  kind: FailureKind;
  message: string;      // user-facing
  retryable: boolean;   // show a Retry button
  retryAfterSeconds?: number;
}

export type Result<T> = { ok: true; data: T } | { ok: false; error: Failure };
