import { expectAccessible } from "./a11y";
import { expect, test } from "./fixtures";

/**
 * The project page (F8): open to anyone, apart from the console's sign-in
 * flow, and linking to it. Not linked from sign-in until it is reworked
 * (the user's review, 2026-10-22). Its screenshots load from the
 * console's own files. No stack needed.
 */

test("the project page is open to anyone, and links to sign-in", async ({ page }) => {
  await page.goto("/project");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Edge-AI surveillance and dispatch for gated estates.",
  );
  await expect(page.getByRole("heading", { name: "From a camera to a guard on the scene" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "The project" })).toBeVisible();
  for (const img of await page.getByRole("img").all()) {
    await img.scrollIntoViewIfNeeded();
    await expect.poll(() => img.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  }
  await expectAccessible(page);
  await page.screenshot({ path: "test-results/project.png", fullPage: true });

  await page.getByRole("link", { name: "Sign in to the console" }).click();
  await expect(page).toHaveURL(/\/login$/);
});
