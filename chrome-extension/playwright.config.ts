import { defineConfig } from "@playwright/test";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

// Browsers live in the project (npm run e2e:install), not in %LOCALAPPDATA%.
process.env.PLAYWRIGHT_BROWSERS_PATH ??= resolve(dirname(fileURLToPath(import.meta.url)), ".playwright-browsers");

// E2E tests load dist/ (run `npm run build` first) into Playwright's Chromium and
// talk to the real backend at http://127.0.0.1:8000 (start it first).
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 90_000,
  expect: { timeout: 30_000 },
  workers: 1,
  reporter: [["list"]],
});
