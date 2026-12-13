// Installs Playwright's Chromium into chrome-extension/.playwright-browsers
// (same path playwright.config.ts uses), so tests don't depend on %LOCALAPPDATA%.
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
process.env.PLAYWRIGHT_BROWSERS_PATH = resolve(here, "../.playwright-browsers");
const r = spawnSync("npx", ["playwright", "install", "chromium"], { stdio: "inherit", shell: true, env: process.env });
process.exit(r.status ?? 1);
