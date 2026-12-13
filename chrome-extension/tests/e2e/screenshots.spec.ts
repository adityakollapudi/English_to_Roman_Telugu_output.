// Not a test: captures screenshots for docs/visual review. Run: npx playwright test screenshots
import { chromium, expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const DIST = resolve(here, "../../dist");
const OUT = process.env.SHOTS_DIR ?? resolve(here, "shots");

for (const scheme of ["light", "dark"] as const) {
  test(`screenshots ${scheme}`, async () => {
    const context = await chromium.launchPersistentContext("", {
      headless: true, channel: "chromium", colorScheme: scheme, viewport: { width: 1100, height: 760 },
      args: [`--disable-extensions-except=${DIST}`, `--load-extension=${DIST}`],
    });
    const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
    const id = new URL(worker.url()).host;
    await context.route("https://web.whatsapp.com/**", (r) =>
      r.fulfill({ contentType: "text/html", body: readFileSync(resolve(here, "whatsapp-stub.html"), "utf-8") }));

    const popup = await context.newPage();
    await popup.setViewportSize({ width: 400, height: 520 });
    await popup.goto(`chrome-extension://${id}/src/popup/index.html`);
    await expect(popup.getByText("Server ready")).toBeVisible();
    await popup.getByPlaceholder("Type your message in English").fill("Can you come home early today? We are going to the temple.");
    await popup.getByRole("button", { name: "Translate" }).click();
    await expect(popup.getByTestId("result-roman")).toBeVisible();
    await popup.screenshot({ path: `${OUT}/popup-${scheme}.png`, fullPage: true });

    const wa = await context.newPage();
    await wa.goto("https://web.whatsapp.com/");
    await wa.getByRole("button", { name: /TeluguConnect: translate/ }).click();
    const panel = wa.locator("#teluguconnect-root .tc-panel");
    await panel.getByPlaceholder("Type your message in English").fill("Happy birthday 🎂 have a great day!");
    await panel.getByRole("button", { name: "Translate" }).click();
    await expect(panel.getByTestId("result-roman")).toBeVisible();
    await panel.getByTestId("insert-telugu").click();
    await expect(panel.getByText("Inserted")).toBeVisible();
    await wa.screenshot({ path: `${OUT}/whatsapp-panel-${scheme}.png` });

    const options = await context.newPage();
    await options.setViewportSize({ width: 760, height: 720 });
    await options.goto(`chrome-extension://${id}/src/options/index.html`);
    await expect(options.getByText("Privacy")).toBeVisible();
    await options.screenshot({ path: `${OUT}/options-${scheme}.png`, fullPage: true });
    await context.close();
  });
}
