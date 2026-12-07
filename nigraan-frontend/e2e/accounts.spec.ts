import { expectAccessible } from "./a11y";
import { HOME, PASSWORD, SIGN_IN_TIMEOUT, expect, needsStack, test } from "./fixtures";

/**
 * Accounts (F2, scene 2): an administrator creates an account on screen; the
 * person signs in with the first password and must choose their own before
 * anything opens (FR-M01-19); the administrator locks the account and the
 * person's open console signs out by itself within five seconds (FR-M01-13);
 * then unlocks it and deactivates it.
 *
 * Each run makes one account with a fresh address and leaves it deactivated:
 * the API never deletes accounts (FR-M13-02), and the list's default status
 * filter leaves deactivated ones out. `make reseed` clears them.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();
test.use({ account: "admin" });

test("an account made on screen, its first sign-in, a lock that signs it out, and its end", async ({
  page,
  browser,
}) => {
  test.setTimeout(240_000);
  const email = `e2e-${Date.now()}@nigraan.example`;
  const name = "Saad Malik";

  // ── The administrator makes the account ─────────────────────────────────────
  await page.goto("/admin/accounts");
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "Accounts" })).toBeVisible();
  await expectAccessible(page, [], ["main"]);

  await main.getByRole("button", { name: "New account" }).click();
  const dialog = page.getByRole("dialog", { name: "New account" });
  await dialog.getByLabel("Full name").fill(name);
  await dialog.getByLabel("Email", { exact: true }).fill(email);
  // With email set up the dialog offers an invitation first; this account is
  // the one handed a first password.
  await dialog.getByRole("radio", { name: /Give a temporary password/ }).check();
  const first = await dialog.getByLabel("First password").inputValue();
  expect(first).toMatch(/^[a-z2-9]{4}(-[a-z2-9]{4}){3}$/);
  // The server's next staff number, shown before saving (FR-M13-02a).
  await expect(dialog.getByLabel("Badge number")).toHaveValue(/^NG-\d{4,}$/);
  await expectAccessible(page, [], ['[role="dialog"]']);
  await dialog.getByRole("button", { name: "Create account" }).click();

  const created = page.getByRole("dialog", { name: "Account created" });
  await expect(created).toContainText(first);
  const badge = (await created.locator(".font-data").first().textContent()) ?? "";
  expect(badge).toMatch(/^NG-\d{4,}$/);
  await created.getByRole("button", { name: "Done" }).click();
  // By the address, which is unique; a name need not be.
  const byEmail = new RegExp(email.replaceAll(".", "[.]"));
  const row = main.getByRole("row", { name: byEmail });
  await expect(row).toContainText("Password change pending");
  await expect(row).toContainText(badge);

  // ── The person signs in elsewhere and must choose a password ───────────────
  // A context of its own, as on another computer. Inside a test a new context
  // inherits the test's options, the administrator's session among them, so it
  // is given an empty one explicitly.
  const theirs = await browser.newContext({
    storageState: { cookies: [], origins: [] },
    viewport: { width: 1280, height: 720 },
    reducedMotion: "reduce",
  });
  const person = await theirs.newPage();
  await person.goto("/login");
  await person.getByLabel("Email").fill(email.toUpperCase());
  await person.getByLabel("Password", { exact: true }).fill(first);
  await person.getByRole("button", { name: /sign in/i }).click();
  await expect(person).toHaveURL(/\/change-password$/, { timeout: SIGN_IN_TIMEOUT });
  await expectAccessible(person);

  // Nothing else opens until it is done.
  await person.goto("/operator");
  await expect(person).toHaveURL(/\/change-password$/);

  const chosen = `kite-${Date.now()}-river`;
  await person.getByLabel("Password you were given").fill(first);
  await person.getByLabel("New password", { exact: true }).fill(chosen);
  await person.getByLabel("New password again").fill(chosen);
  await person.getByRole("button", { name: "Save password" }).click();
  await expect(person).toHaveURL(HOME.operator, { timeout: SIGN_IN_TIMEOUT });
  // The live socket connects after a full bcrypt sign-in; give it the sign-in's allowance.
  await expect(person.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: SIGN_IN_TIMEOUT,
  });

  // ── The administrator locks it; the open console signs out by itself ───────
  // The lock is counted on the Accounts tab and in the header's Admin total.
  const accountsTab = page.getByRole("navigation", { name: "Administration" }).getByRole("link", {
    name: /^Accounts/,
  });
  const adminTab = page.getByRole("navigation", { name: "Screens" }).getByRole("link", { name: /^Admin/ });
  const before = await needing(accountsTab);
  const totalBefore = await needing(adminTab);
  await row.getByRole("button", { name: `Manage ${name}` }).click();
  await page.getByRole("menuitem", { name: "Lock" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Lock account" }).click();
  await expect(main.getByRole("status")).toContainText("locked");
  await expect(row).toContainText("Locked");
  await expect.poll(() => needing(accountsTab)).toBe(before + 1);
  await expect.poll(() => needing(adminTab)).toBe(totalBefore + 1);
  await expect(person).toHaveURL(/\/login$/, { timeout: 5_000 });

  await person.getByLabel("Email").fill(email);
  await person.getByLabel("Password", { exact: true }).fill(chosen);
  await person.getByRole("button", { name: /sign in/i }).click();
  // Refused as a wrong password is: a distinct "locked" answer would tell
  // anyone typing the email that the account exists (O-29).
  await expect(person.getByRole("alert")).toContainText("Email or password is incorrect", {
    timeout: SIGN_IN_TIMEOUT,
  });
  await theirs.close();

  // ── Unlocked, then deactivated, and out of the default list ─────────────────
  await row.getByRole("button", { name: `Manage ${name}` }).click();
  await page.getByRole("menuitem", { name: "Unlock" }).click();
  await expect(main.getByRole("status")).toContainText("unlocked");
  await expect.poll(() => needing(accountsTab)).toBe(before);
  await row.getByRole("button", { name: `Manage ${name}` }).click();
  await page.getByRole("menuitem", { name: "Deactivate" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Deactivate" }).click();
  await expect(main.getByRole("status")).toContainText("deactivated");
  await expect(main.getByRole("row", { name: byEmail })).toHaveCount(0);
  await main.getByRole("button", { name: /^Status: Current accounts/ }).click();
  await page.getByRole("menuitemcheckbox", { name: /^Deactivated/ }).click();
  await page.keyboard.press("Escape");
  await expect(main.getByRole("row", { name: byEmail })).toContainText("Deactivated");
});

test("admin opens on accounts, its tabs counting what needs the administrator", async ({ page }) => {
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin\/accounts$/);
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "Accounts" })).toBeVisible();
  const tabs = page.getByRole("navigation", { name: "Administration" }).getByRole("link");
  await expect(tabs).toHaveText([/^Accounts/, /^Cameras/, "Zones", "AI settings", /^System/, "Audit log"]);

  // Each count is the server's: locked or paused accounts, offline cameras.
  const accounts = (await (await page.request.get("/api/v1/admin/users")).json()) as {
    is_active: boolean;
    locked_by_admin: boolean;
    paused_until: string | null;
  }[];
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as { status: string }[];
  const needAccounts = accounts.filter((a) => a.is_active && (a.locked_by_admin || a.paused_until)).length;
  const needCameras = cameras.filter((c) => c.status === "OFFLINE").length;
  await expect.poll(() => needing(tabs.nth(0))).toBe(needAccounts);
  await expect.poll(() => needing(tabs.nth(1))).toBe(needCameras);
  const adminTab = page.getByRole("navigation", { name: "Screens" }).getByRole("link", { name: /^Admin/ });
  await expect.poll(() => needing(adminTab)).toBe(needAccounts + needCameras);
  await expectAccessible(page, [], ["main"]);
});

test("the filters take several roles and states at once", async ({ page }) => {
  await page.goto("/admin/accounts");
  const main = page.getByRole("main");
  const rows = main.getByRole("table").getByRole("row");
  await expect(rows.nth(1)).toBeVisible();

  await main.getByRole("button", { name: "Role: All roles" }).click();
  await page.getByRole("menuitemcheckbox", { name: /^Operator/ }).click();
  await page.getByRole("menuitemcheckbox", { name: /^Field guard/ }).click();
  await page.keyboard.press("Escape");
  await expect(main.getByRole("button", { name: "Role: Operator, Field guard" })).toBeVisible();
  for (const role of await rows.locator("td:nth-child(2)").allTextContents())
    expect(["Operator", "Field guard"]).toContain(role.trim());

  // Clear goes back to every role; the status filter's default is every state but Deactivated.
  await main.getByRole("button", { name: /^Role:/ }).click();
  await page.getByRole("menuitem", { name: "Clear" }).click();
  await page.keyboard.press("Escape");
  await expect(main.getByRole("button", { name: "Role: All roles" })).toBeVisible();
  await expect(main.getByRole("button", { name: "Status: Current accounts" })).toBeVisible();
  await expectAccessible(page, [], ["main"]);
});

test("the seeded development password cannot be given to a new account", async ({ page }) => {
  await page.goto("/admin/accounts");
  await page.getByRole("main").getByRole("button", { name: "New account" }).click();
  const dialog = page.getByRole("dialog", { name: "New account" });
  await dialog.getByLabel("Full name").fill("Test Person");
  await dialog.getByLabel("Email", { exact: true }).fill(`e2e-refused-${Date.now()}@nigraan.example`);
  await dialog.getByRole("radio", { name: /Give a temporary password/ }).check();
  await dialog.getByLabel("First password").fill(PASSWORD);
  await dialog.getByRole("button", { name: "Create account" }).click();
  await expect(dialog.getByRole("alert")).toContainText("commonly used");
});

/** The count a tab carries, read from the words its accessible name ends with; 0 without one. */
async function needing(tab: import("@playwright/test").Locator): Promise<number> {
  const text = (await tab.textContent()) ?? "";
  return Number(/(\d+) \w+ needs? attention/.exec(text)?.[1] ?? 0);
}
