import { expect, test } from "@playwright/test";

import { expectAccessible } from "./a11y";

/** Sign-in is the one screen every user sees, and it needs no API to render. */

test("the sign-in page is accessible", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("button", { name: /sign in/i })).toBeVisible();
  await expectAccessible(page);
});
