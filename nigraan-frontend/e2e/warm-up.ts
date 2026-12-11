import { chromium, type FullConfig } from "@playwright/test";

/**
 * A cold Vite dev server optimises its dependencies on the first page load and
 * then reloads the page, which made every first test time out waiting for a
 * page that had just been thrown away. Load each route twice before the tests
 * start, so they meet a warm server. The signed-in screens load on demand and
 * sit behind sign-in, so their modules are imported directly instead.
 */

const SCREENS = [
  "/src/domains/operator/OperatorConsole.tsx",
  "/src/domains/command/CommandConsole.tsx",
  "/src/domains/analytics/AnalyticsPage.tsx",
];
export default async function warmUp(config: FullConfig): Promise<void> {
  // A built console (demo mode, NIGRAAN_CONSOLE_URL) is compiled already, and
  // has no `/src` to import from: nothing to warm.
  if (process.env.NIGRAAN_CONSOLE_URL) return;
  const baseURL = config.projects[0].use.baseURL;
  // The project's browser: in CI that is the runner's own Chrome, and nothing
  // else is installed there (playwright.config.ts).
  const browser = await chromium.launch({ channel: config.projects[0].use.channel });
  try {
    const page = await browser.newPage();
    for (let pass = 0; pass < 2; pass++) {
      for (const path of ["/login", "/design"]) {
        await page.goto(`${baseURL}${path}`, { waitUntil: "networkidle", timeout: 120_000 });
      }
    }
    // The first import can find a dependency not yet optimised (the map's
    // tile renderer, say), and Vite reloads the page under it; the second
    // meets the optimised bundle.
    for (let pass = 0; ; pass++) {
      try {
        await page.evaluate(
          (modules) => Promise.all(modules.map((m) => import(/* @vite-ignore */ m))),
          SCREENS,
        );
        break;
      } catch (error) {
        if (pass === 2) throw error;
        await page.goto(`${baseURL}/login`, { waitUntil: "networkidle", timeout: 120_000 });
      }
    }
  } finally {
    await browser.close();
  }
}
