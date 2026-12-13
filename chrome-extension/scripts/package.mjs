// Release package for the Chrome Web Store (Phase 8).
//
//   npm run package -- --backend https://api.example.com
//
// 1. type-checks, runs the unit tests, builds with the production server as the default
// 2. narrows the manifest: host permission only for that server; other servers https-only
// 3. zips dist/ into release/teluguconnect-chrome-<version>.zip
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const arg = process.argv.indexOf("--backend");
const backend = arg > 0 ? process.argv[arg + 1] : undefined;
let url;
try {
  url = new URL(backend ?? "");
} catch {
  console.error("Usage: npm run package -- --backend https://your-server");
  process.exit(2);
}
if (url.protocol !== "https:" || url.username || url.password || url.search || url.hash) {
  console.error("The release server must be a plain https:// URL (no credentials, ? or #).");
  process.exit(2);
}
const backendUrl = `${url.origin}${url.pathname}`.replace(/\/+$/, "");

// Started via `npm run package`, so npm's own CLI script is known: run it with this Node (no shell).
const npmCli = process.env.npm_execpath;
if (!npmCli) {
  console.error("Run this with: npm run package -- --backend https://your-server");
  process.exit(2);
}
const npm = (args, env = {}) =>
  execFileSync(process.execPath, [npmCli, ...args], { cwd: root, stdio: "inherit", env: { ...process.env, ...env } });

npm(["test"]);
npm(["run", "build"], { VITE_DEFAULT_BACKEND_URL: backendUrl });

const manifestPath = resolve(root, "dist", "manifest.json");
const manifest = JSON.parse(readFileSync(manifestPath, "utf-8"));
manifest.host_permissions = [`${url.origin}/*`];
manifest.optional_host_permissions = ["https://*/*"];  // users may switch to another https server
writeFileSync(manifestPath, JSON.stringify(manifest, null, 2));

const outDir = resolve(root, "release");
mkdirSync(outDir, { recursive: true });
const zip = resolve(outDir, `teluguconnect-chrome-${manifest.version}.zip`);
rmSync(zip, { force: true });
if (process.platform === "win32") {
  execFileSync("powershell", ["-NoProfile", "-Command",
    `Compress-Archive -Path '${resolve(root, "dist")}\\*' -DestinationPath '${zip}'`], { stdio: "inherit" });
} else {
  execFileSync("zip", ["-qr", zip, "."], { cwd: resolve(root, "dist"), stdio: "inherit" });
}
console.log(`\nRelease package: ${zip}\nDefault server: ${backendUrl}\nHost permission: ${url.origin}/*`);
