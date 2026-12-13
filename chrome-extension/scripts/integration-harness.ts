// Phase 7: run the shared integration cases through the extension's real API client
// (src/services/api.ts, the same code the background worker uses).
//
// Usage (normally started by integration/run_all.py):
//   TC_CASES=...resolved_cases.json TC_OUT=...chrome.json npx vite-node scripts/integration-harness.ts
import { readFileSync, writeFileSync } from "node:fs";
import { health, translate } from "../src/services/api";
import type { OutputFormat, Tone } from "../src/services/types";

interface Case {
  id: string;
  op: "translate" | "health";
  base_url: string;
  text: string;
  tone: Tone;
  output_format: OutputFormat;
  timeout_ms: number;
  access_key?: string;
}

async function runCase(c: Case): Promise<Record<string, unknown>> {
  const started = performance.now();
  let out: Record<string, unknown>;
  if (c.op === "health") {
    const r = await health(c.base_url, { timeoutMs: c.timeout_ms, accessKey: c.access_key || undefined });
    out = r.ok ? { ok: true, status: r.data.status } : failure(r.error);
  } else {
    const r = await translate(c.base_url, { text: c.text, tone: c.tone, output_format: c.output_format },
      { timeoutMs: c.timeout_ms, accessKey: c.access_key || undefined });
    out = r.ok
      ? { ok: true, original: r.data.original, telugu: r.data.telugu, roman_telugu: r.data.roman_telugu }
      : failure(r.error);
  }
  return { id: c.id, ...out, ms: Math.round(performance.now() - started) };
}

function failure(e: { kind: string; message: string; retryable: boolean; retryAfterSeconds?: number }) {
  return { ok: false, kind: e.kind, message: e.message, retryable: e.retryable, retry_after: e.retryAfterSeconds ?? null };
}

const cases: Case[] = JSON.parse(readFileSync(process.env.TC_CASES!, "utf-8"));
const results = [];
for (const c of cases) results.push(await runCase(c));  // one at a time, like a user
writeFileSync(process.env.TC_OUT!, JSON.stringify({ client: "chrome", results }, null, 1), "utf-8");
console.log(`chrome: ${results.length} cases done`);
