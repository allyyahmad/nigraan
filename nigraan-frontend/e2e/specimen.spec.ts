import { expect, test } from "@playwright/test";

import { expectAccessible } from "./a11y";

/**
 * The F0 design specimen (`/design`, development builds only): the primitives
 * every later screen is built from, audited in both themes and with the one
 * blocking surface open. Held to axe's best-practice rules as well as WCAG,
 * because everything else inherits from it.
 */

test.beforeEach(async ({ page }) => {
  await page.goto("/design");
  await expect(page.getByRole("heading", { level: 1, name: "Nigraan design system" })).toBeVisible();
});

for (const theme of ["Dark", "Light"]) {
  test(`is accessible in the ${theme.toLowerCase()} theme`, async ({ page }) => {
    await page.getByRole("button", { name: new RegExp(`^${theme}$`, "i") }).click();
    await expectAccessible(page, ["best-practice"]);
  });
}

test("the CRITICAL dialog traps focus, ignores Escape and is accessible", async ({ page }) => {
  await page.getByRole("button", { name: "Trigger CRITICAL" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: /acknowledge/i })).toBeFocused();
  await expectAccessible(page, ["best-practice"]);

  await page.keyboard.press("Escape");
  await expect(dialog).toBeVisible();

  await dialog.getByRole("button", { name: /acknowledge/i }).click();
  await expect(dialog).toBeHidden();
});
