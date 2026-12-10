import { expect, test } from "@playwright/test";

/**
 * F9's visual regression: the design-system specimen (`/design`, every token
 * and component in one static page) and the project page, in both themes,
 * against committed baselines. A change to a token, a component or the type
 * shows up as a pixel difference here before it reaches a screen. The live
 * screens are not baselined: their data, clocks and video change every second.
 *
 * Refresh the baselines after an intended change: `npx playwright test
 * e2e/visual.spec.ts --update-snapshots`, and review the images in the diff.
 */

// The baselines are rendered on the project's Windows development machine;
// Linux CI draws fonts differently, so it would compare against nothing.
test.skip(process.platform !== "win32", "visual baselines are Windows renderings");

for (const theme of ["dark", "light"] as const) {
  test(`the design specimen, ${theme}`, async ({ page }) => {
    await page.goto("/design");
    await page.getByRole("heading", { level: 1 }).waitFor();
    // By the page's own switch: it sets the theme itself, and an attribute set
    // from outside was overridden, so both baselines were the dark one.
    await page.getByRole("button", { name: theme, exact: true }).click();
    await page.evaluate(() => document.fonts.ready);
    await expect(page).toHaveScreenshot(`specimen-${theme}.png`, {
      fullPage: true,
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });

  test(`the project page, ${theme}`, async ({ page }) => {
    await page.goto("/project");
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.evaluate((t) => document.documentElement.setAttribute("data-theme", t), theme);
    for (const img of await page.getByRole("img").all()) {
      await img.scrollIntoViewIfNeeded();
      await expect.poll(() => img.evaluate((el) => (el as HTMLImageElement).complete)).toBe(true);
    }
    await page.evaluate(() => document.fonts.ready);
    await expect(page).toHaveScreenshot(`project-${theme}.png`, {
      fullPage: true,
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });
}
