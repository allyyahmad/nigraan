import { chromium, type FullConfig } from "@playwright/test";

/**
 * A cold Vite dev server optimises its dependencies on the first page load and
 * then reloads the page, which made every first test time out waiting for a
 * page that had just been thrown away. Load each route twice before the tests
 * start, so they meet a warm server.
 */
export default async function warmUp(config: FullConfig): Promise<void> {
  const baseURL = config.projects[0].use.baseURL;
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    for (let pass = 0; pass < 2; pass++) {
      for (const path of ["/login", "/design"]) {
        await page.goto(`${baseURL}${path}`, { waitUntil: "networkidle", timeout: 120_000 });
      }
    }
  } finally {
    await browser.close();
  }
}
