import { expect, needsStack, test } from "./fixtures";

/**
 * NFR-PER-6's two seconds (F9; the budget F1 set): the production build's
 * sign-in page and, signed in, the operator's and security command's consoles,
 * from navigation to their first data on screen, on the estate's LAN
 * (unthrottled) and on a 4G-like link as a harder case, from a cold cache.
 * Opt in, against `vite preview` of a build: `PERF_BASE=http://localhost:4173
 * npx playwright test e2e/load-time.spec.ts`. A session cookie is the host's,
 * whatever the port, so the dev server's sign-in serves the preview too.
 *
 * In development the browser, the API and the pipeline's CPU inference share
 * one machine; on site the console runs on the operator's own PC. F9 measured
 * the consoles at 1.2 to 1.9 s with the pipeline stopped (`docker compose stop
 * pipeline`) and about 2.05 s with it running, most of the difference the API
 * answering under load: the figure to take again on the site's mini-PC.
 */

type Page = import("@playwright/test").Page;

const BASE = process.env.PERF_BASE;
test.skip(!BASE, "set PERF_BASE to a production build (vite preview)");

const LINKS = [
  { name: "the estate LAN", conditions: null },
  // About 9 Mbps down, 40 ms round trip.
  {
    name: "a 4G-like link",
    conditions: { latency: 40, downloadThroughput: 1_125_000, uploadThroughput: 375_000 },
  },
] as const;

async function timeLoad(page: Page, link: (typeof LINKS)[number], path: string, ready: () => Promise<void>) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  if (link.conditions)
    await cdp.send("Network.emulateNetworkConditions", { offline: false, ...link.conditions });
  const started = Date.now();
  await page.goto(`${BASE}${path}`);
  await ready();
  const ms = Date.now() - started;
  console.log(`${path} ready on ${link.name}: ${ms} ms`);
  test.info().annotations.push({ type: `${path} on ${link.name}`, description: `${ms} ms` });
  expect(ms).toBeLessThan(2000);
}

for (const link of LINKS) {
  test(`the sign-in page is ready within two seconds on ${link.name}`, async ({ page }) => {
    await timeLoad(page, link, "/login", () =>
      expect(page.getByRole("button", { name: "Sign in" })).toBeVisible(),
    );
  });
}

test.describe("signed in", () => {
  needsStack();

  test.describe("as the operator", () => {
    test.use({ account: "operator" });
    for (const link of LINKS) {
      test(`the console shows its queue within two seconds on ${link.name}`, async ({ page }) => {
        await timeLoad(page, link, "/operator", () =>
          expect(
            page.getByRole("complementary", { name: "Alerts" }).getByRole("option").first(),
          ).toBeVisible(),
        );
      });
    }
  });

  test.describe("as security command", () => {
    test.use({ account: "command" });
    for (const link of LINKS) {
      test(`the map and its queue within two seconds on ${link.name}`, async ({ page }) => {
        await timeLoad(page, link, "/command", async () => {
          await expect(page.getByRole("region", { name: "Estate map" })).toBeVisible();
          await expect(
            page.getByRole("complementary", { name: "Alerts" }).getByRole("option").first(),
          ).toBeVisible();
        });
      });
    }
  });
});
