import type { APIRequestContext } from "@playwright/test";

import { expectAccessible } from "./a11y";
import { HOME, SIGN_IN_TIMEOUT, expect, needsStack, test } from "./fixtures";

/**
 * Email (step 2 of the demo plan): an administrator invites someone, who opens
 * the emailed link and chooses their own password; and a person who forgot
 * theirs asks for a link from the sign-in page and chooses a new one.
 *
 * The email is read from Mailpit, where compose sends every message while
 * developing, the way the person would read their inbox. The link in it points
 * at the console on 5173; the test opens the same path on its own server.
 *
 * Needs `make demo` with Mailpit; skips where there is no API (CI has none).
 */

const MAILPIT = process.env.NIGRAAN_MAILPIT_URL ?? "http://localhost:8025";

needsStack();

/** The newest emailed link to this address, waiting for it to arrive. */
async function linkFor(request: APIRequestContext, address: string, count = 1): Promise<string> {
  let path = "";
  await expect
    .poll(
      async () => {
        const search = await request.get(`${MAILPIT}/api/v1/search`, {
          params: { query: `to:"${address}"` },
        });
        const found = ((await search.json()) as { messages: { ID: string }[] }).messages;
        if (found.length < count) return "";
        const message = await request.get(`${MAILPIT}/api/v1/message/${found[0].ID}`);
        const text = ((await message.json()) as { Text: string }).Text;
        path = /\/set-password#[A-Za-z0-9_-]+/.exec(text)?.[0] ?? "";
        return path;
      },
      { timeout: 15_000 },
    )
    .not.toBe("");
  return path;
}

const STRONG = () => `kite-${Math.random().toString(36).slice(2)}-${Date.now().toString(36)}`;

test.describe("an invitation", () => {
  test.use({ account: "admin" });

  test("is sent from the new-account dialog and lets the person choose their own password", async ({
    page,
    browser,
    request,
  }) => {
    test.setTimeout(120_000);
    const email = `e2e-invite-${Date.now()}@nigraan.example`;
    await page.goto("/admin/accounts");
    const main = page.getByRole("main");
    await main.getByRole("button", { name: "New account" }).click();
    const dialog = page.getByRole("dialog", { name: "New account" });
    await dialog.getByLabel("Full name").fill("Hina Farooq");
    await dialog.getByLabel("Email", { exact: true }).fill(email);
    await expect(dialog.getByRole("radio", { name: /Send an invitation/ })).toBeChecked();
    await expect(dialog.getByLabel("First password")).toHaveCount(0);
    await dialog.getByRole("button", { name: "Create and invite" }).click();

    const created = page.getByRole("dialog", { name: "Account created" });
    await expect(created.getByRole("status")).toContainText(`Invitation sent to ${email}`);
    await created.getByRole("button", { name: "Done" }).click();
    await expect(main.getByRole("row", { name: new RegExp(email) })).toContainText(
      "Invited, not yet accepted",
    );

    // The person, in a browser of their own.
    const theirs = await browser.newContext({ storageState: { cookies: [], origins: [] } });
    const person = await theirs.newPage();
    await person.goto(await linkFor(request, email));
    await expect(person.getByRole("heading", { name: "Welcome, Hina" })).toBeVisible();
    await expect(person).toHaveURL(/\/set-password$/);
    await expectAccessible(person);
    const password = STRONG();
    await person.getByLabel("New password", { exact: true }).fill(password);
    await person.getByLabel("New password again").fill(password);
    await person.getByRole("button", { name: "Save password" }).click();
    await expect(person.getByRole("heading", { name: "Your password is set" })).toBeVisible();

    await person.getByRole("button", { name: "Sign in" }).click();
    await expect(person.getByLabel("Email")).toHaveValue(email);
    await person.getByLabel("Password", { exact: true }).fill(password);
    await person.getByRole("button", { name: "Sign in" }).click();
    await expect(person).toHaveURL(HOME.operator, { timeout: SIGN_IN_TIMEOUT });

    // ── Later, the same person forgets it ───────────────────────────────────
    await theirs.clearCookies();
    await person.goto("/login");
    await person.getByLabel("Email").fill(email);
    await person.getByRole("link", { name: "Forgotten your password?" }).click();
    await expect(person.getByLabel("Email")).toHaveValue(email);
    await person.getByRole("button", { name: "Email me a link" }).click();
    await expect(person.getByRole("heading", { name: "Check your inbox" })).toBeVisible();

    const reset = await linkFor(request, email, 2);
    await person.goto(reset);
    await expect(person.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
    const renewed = STRONG();
    await person.getByLabel("New password", { exact: true }).fill(renewed);
    await person.getByLabel("New password again").fill(renewed);
    await person.getByRole("button", { name: "Save password" }).click();
    await expect(person.getByText("Every session on your account was signed out")).toBeVisible();

    // The link worked once. (From another page: a change after the # alone
    // would not load the page again.)
    await person.goto("/login");
    await person.goto(reset);
    await expect(person.getByRole("heading", { name: "This link no longer works" })).toBeVisible();
    await theirs.close();
  });
});

test.describe("a forgotten password", () => {
  test("starts from the sign-in page, which says nothing about who has an account", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email").fill("nobody-here@nigraan.example");
    await page.getByRole("link", { name: "Forgotten your password?" }).click();
    await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
    await expect(page.getByLabel("Email")).toHaveValue("nobody-here@nigraan.example");
    await expectAccessible(page);
    await page.getByRole("button", { name: "Email me a link" }).click();
    await expect(page.getByRole("heading", { name: "Check your inbox" })).toBeVisible();
    await expect(page.getByText("If an account uses that address")).toBeVisible();
  });

  test("a link that was used or made up says so and offers a new one", async ({ page }) => {
    await page.goto("/set-password#notarealtokenbutlongenough0000");
    await expect(page.getByRole("heading", { name: "This link no longer works" })).toBeVisible();
    await page.getByRole("button", { name: "Email me a new link" }).click();
    await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
  });
});
