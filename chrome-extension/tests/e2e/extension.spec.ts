// End-to-end: the built extension (dist/) in Playwright's Chromium, against the
// real backend at http://127.0.0.1:8000 and a WhatsApp stand-in page.
//   npm run build && npx playwright test
import { chromium, expect, test, type BrowserContext, type Page, type Worker } from "@playwright/test";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const DIST = resolve(here, "../../dist");
const STUB = readFileSync(resolve(here, "whatsapp-stub.html"), "utf-8");

let context: BrowserContext;
let worker: Worker;
let extensionId: string;

test.beforeAll(async () => {
  context = await chromium.launchPersistentContext("", {
    headless: true,
    channel: "chromium", // new headless mode: supports extensions
    args: [`--disable-extensions-except=${DIST}`, `--load-extension=${DIST}`],
  });
  worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
  extensionId = new URL(worker.url()).host;
  // Record what the extension sends to the backend (bodies only, in memory).
  await worker.evaluate(() => {
    const g = globalThis as unknown as { __sent: string[]; fetch: typeof fetch };
    const original = g.fetch.bind(globalThis);
    g.__sent = [];
    g.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.body) g.__sent.push(String(init.body));
      return original(input, init);
    };
  });
  await context.route("https://web.whatsapp.com/**", (route) =>
    route.fulfill({ status: 200, contentType: "text/html", body: STUB }));
});

test.afterAll(async () => {
  await context?.close();
});

const sentBodies = () => worker.evaluate(() => (globalThis as unknown as { __sent: string[] }).__sent.splice(0));

async function openWhatsApp(hash = ""): Promise<Page> {
  const page = await context.newPage();
  await page.goto(`https://web.whatsapp.com/${hash}`);
  await expect(page.locator("#teluguconnect-root")).toBeAttached();
  return page;
}

// Playwright CSS selectors pierce open shadow roots.
const panel = (page: Page) => page.locator("#teluguconnect-root .tc-panel");

test("popup translates and shows both outputs", async () => {
  const page = await context.newPage();
  await page.goto(`chrome-extension://${extensionId}/src/popup/index.html`);
  await expect(page.getByText("Server ready")).toBeVisible();
  await page.getByPlaceholder("Type your message in English").fill("Where are you going?");
  await page.getByRole("button", { name: "Translate" }).click();
  await expect(page.getByTestId("result-telugu")).toHaveText(/[ఀ-౿]/);
  await expect(page.getByTestId("result-roman")).toHaveText(/^[A-Z][a-z]/);
  await expect(page.getByTestId("result-telugu")).not.toContainText("మీరు"); // casual by default
  expect((await sentBodies()).map((b) => JSON.parse(b).text)).toEqual(["Where are you going?"]);
  await page.close();
});

test("WhatsApp: translate, insert, never send, never read the chat", async () => {
  const page = await openWhatsApp();
  await page.getByRole("button", { name: /TeluguConnect: translate/ }).click();
  await expect(panel(page)).toBeVisible();

  const input = panel(page).getByPlaceholder("Type your message in English");
  await expect(input).toBeFocused();
  await input.pressSequentially("Can you call me at 7:30?");
  await expect(input).toHaveValue("Can you call me at 7:30?"); // WhatsApp didn't steal the focus
  await input.press("Control+Enter");

  const telugu = panel(page).getByTestId("result-telugu");
  await expect(telugu).toHaveText(/[ఀ-౿]/);
  await expect(telugu).toContainText("7:30");
  const teluguText = (await telugu.textContent())!;

  await panel(page).getByTestId("insert-telugu").click();
  await expect(panel(page).getByText("Inserted into the message box")).toBeVisible();
  await expect(page.locator("footer [contenteditable]")).toHaveText(teluguText);

  // Nothing was sent, and only the submitted text left the browser.
  expect(await page.evaluate(() => (window as unknown as { __sent: number }).__sent)).toBe(0);
  expect(await page.evaluate(() => (window as unknown as { __enter: number }).__enter)).toBe(0);
  const bodies = await sentBodies();
  expect(bodies).toHaveLength(1);
  expect(JSON.parse(bodies[0]).text).toBe("Can you call me at 7:30?");
  expect(bodies.join()).not.toContain("PRIVATE-CHAT-MESSAGE");
  await page.close();
});

test("WhatsApp editor that handles paste (like Lexical): inserts once, Roman option", async () => {
  const page = await openWhatsApp("#lexical");
  await page.getByRole("button", { name: /TeluguConnect: translate/ }).click();
  const input = panel(page).getByPlaceholder("Type your message in English");
  await input.fill("Thank you");
  await panel(page).getByRole("button", { name: "Translate" }).click();
  const roman = panel(page).getByTestId("result-roman");
  await expect(roman).toHaveText(/\w/);
  await panel(page).getByTestId("insert-roman").click();
  await expect(page.locator("footer [contenteditable] p")).toHaveCount(1); // inserted exactly once
  await expect(page.locator("footer [contenteditable]")).toHaveText((await roman.textContent())!);
  expect(await page.evaluate(() => (window as unknown as { __pasteHandled: boolean }).__pasteHandled)).toBe(true);
  expect(await page.evaluate(() => (window as unknown as { __sent: number }).__sent)).toBe(0);
  await sentBodies();
  await page.close();
});

test("'Use WhatsApp draft' reads the message box only when clicked", async () => {
  const page = await openWhatsApp();
  await page.locator("footer [contenteditable]").fill("See you tomorrow");
  await page.getByRole("button", { name: /TeluguConnect: translate/ }).click();
  expect(await sentBodies()).toHaveLength(0); // opening the panel sends nothing
  await panel(page).getByRole("button", { name: "Use WhatsApp draft" }).click();
  await expect(panel(page).getByPlaceholder("Type your message in English")).toHaveValue("See you tomorrow");
  expect(await sentBodies()).toHaveLength(0); // still nothing until Translate
  await page.close();
});

test("no chat open: Insert explains instead of failing silently", async () => {
  const page = await openWhatsApp();
  await page.evaluate(() => document.getElementById("main")!.remove());
  await page.getByRole("button", { name: /TeluguConnect: translate/ }).click();
  await panel(page).getByPlaceholder("Type your message in English").fill("Hello");
  await panel(page).getByRole("button", { name: "Translate" }).click();
  await expect(panel(page).getByTestId("result-telugu")).toHaveText(/[ఀ-౿]/);
  await panel(page).getByTestId("insert-telugu").click();
  await expect(panel(page).getByText("Open a chat in WhatsApp first")).toBeVisible();
  await sentBodies();
  await page.close();
});

test("server unreachable: friendly error with Retry, then recovers", async () => {
  await worker.evaluate(() => {
    const g = globalThis as unknown as { fetch: typeof fetch; __realFetch?: typeof fetch };
    g.__realFetch = g.fetch;
    g.fetch = () => Promise.reject(new TypeError("Failed to fetch"));
  });
  const page = await openWhatsApp();
  await page.getByRole("button", { name: /TeluguConnect: translate/ }).click();
  await panel(page).getByPlaceholder("Type your message in English").fill("Good morning");
  await panel(page).getByRole("button", { name: "Translate" }).click();
  await expect(panel(page).getByRole("alert")).toContainText("Can't reach the TeluguConnect server");
  await expect(panel(page).getByPlaceholder("Type your message in English")).toHaveValue("Good morning"); // text kept

  await worker.evaluate(() => {
    const g = globalThis as unknown as { fetch: typeof fetch; __realFetch?: typeof fetch };
    g.fetch = g.__realFetch!;
  });
  await panel(page).getByRole("button", { name: "Retry" }).click();
  await expect(panel(page).getByTestId("result-telugu")).toHaveText(/[ఀ-౿]/);
  await page.close();
});

test("Escape closes the panel; the button can be hidden in Settings", async () => {
  const page = await openWhatsApp();
  await page.getByRole("button", { name: /TeluguConnect: translate/ }).click();
  await panel(page).getByPlaceholder("Type your message in English").press("Escape");
  await expect(panel(page)).toBeHidden();

  const options = await context.newPage();
  await options.goto(`chrome-extension://${extensionId}/src/options/index.html`);
  await options.getByLabel("Show the తె button on WhatsApp Web").uncheck();
  await expect(page.getByRole("button", { name: /TeluguConnect: translate/ })).toBeHidden();
  await options.getByLabel("Show the తె button on WhatsApp Web").check();
  await expect(page.getByRole("button", { name: /TeluguConnect: translate/ })).toBeVisible();

  await options.getByLabel("Translation server").fill("http://example.com");
  await options.getByRole("button", { name: "Test & save" }).click();
  await expect(options.getByText(/Use https:\/\//)).toBeVisible(); // plain http refused for non-local
  await options.close();
  await page.close();
});
