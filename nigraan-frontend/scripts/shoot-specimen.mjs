/**
 * Screenshot the F0 design specimen so it can be reviewed without running it.
 *
 *   pnpm dev --port 5199            (in another terminal)
 *   node scripts/shoot-specimen.mjs [outDir]
 *
 * Captures the full page and each section in both themes at 1440 px, the
 * CRITICAL dialog, and the minimum supported viewport (1280 × 720, NFR-POR-2). Uses the Playwright
 * already in devDependencies.
 */

import { mkdirSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "playwright";

const out = process.argv[2] ?? "specimen-shots";
const url = process.env.SPECIMEN_URL ?? "http://localhost:5199/design";
mkdirSync(out, { recursive: true });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  await page.goto(url, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);

  // Wait for the specimen itself, not just the network: on a cold dev server
  // Vite re-optimises new dependencies and reloads the page once, and a
  // screenshot taken on "networkidle" alone captured that blank reload.
  await page.getByRole("heading", { level: 1 }).waitFor();
  await page.evaluate(() => document.fonts.ready);

  const sections = ["colour", "type", "severity", "queue", "cameras", "alerts", "controls", "states"];
  for (const theme of ["dark", "light"]) {
    await page.getByRole("button", { name: new RegExp(`^${theme}$`, "i") }).click();
    await page.waitForTimeout(150);
    await page.screenshot({ path: join(out, `specimen-${theme}.png`), fullPage: true });
    for (const id of sections) {
      await page.locator(`#${id}`).screenshot({ path: join(out, `${theme}-${id}.png`) });
    }
  }
  await page.getByRole("button", { name: /^dark$/i }).click();

  await page.getByRole("button", { name: /trigger critical/i }).click();
  await page.getByRole("alertdialog").waitFor();
  await page.waitForTimeout(250);
  await page.screenshot({ path: join(out, "critical-dialog.png") });
  await page.getByRole("button", { name: /acknowledge/i }).click();

  await page.setViewportSize({ width: 1280, height: 720 });
  await page.locator("#queue").scrollIntoViewIfNeeded();
  await page.screenshot({ path: join(out, "queue-1280x720.png") });

  console.log(`wrote ${2 + sections.length * 2 + 2} screenshots to ${out}`);
} finally {
  await browser.close();
}
