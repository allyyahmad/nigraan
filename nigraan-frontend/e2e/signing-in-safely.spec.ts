import { expectAccessible } from "./a11y";
import {
  HOME,
  PASSWORD,
  SIGN_IN_TIMEOUT,
  expect,
  giveTheCode,
  needsStack,
  redis,
  sessionIdOf,
  signInThroughTheForm,
  test,
  totpCode,
} from "./fixtures";

/**
 * Signing in safely (F2, scene 3): the second factor for administrators and
 * security command (FR-M01-12), the twelve-hour end of every session
 * (FR-M01-16), and the idle sign-out of desk roles (FR-M01-17).
 *
 * The limits are reached by moving a session's own record in Redis (when it
 * began, when the person last did something), which is what the server reads;
 * the page then meets the limit as it would at the real hour. Each journey
 * signs in afresh in a context of its own, so ending its session ends no other
 * test's.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();

const fresh = { storageState: { cookies: [], origins: [] } };

test.describe("the second factor", () => {
  test.use(fresh);

  test("the administrator's password alone opens nothing, and the code lets them in", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email").fill("admin@nigraan.example");
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page).toHaveURL(/\/sign-in\/code$/, { timeout: SIGN_IN_TIMEOUT });
    await expect(page.getByRole("heading", { name: "Enter your code" })).toBeVisible();
    await expectAccessible(page);

    // Nothing behind the password alone.
    expect((await page.request.get("/api/v1/auth/session")).status()).toBe(401);

    await giveTheCode(page);
    await expect(page).toHaveURL(HOME.admin, { timeout: SIGN_IN_TIMEOUT });
  });
});

test.describe("setting up an authenticator", () => {
  test.use({ account: "admin" });

  test("a new security command account sets its authenticator up at its first sign-in, and an administrator can reset it", async ({
    page,
    browser,
  }) => {
    test.setTimeout(240_000);
    const email = `e2e-totp-${Date.now()}@nigraan.example`;
    const first = `kite-${Date.now()}-first`;
    const csrf = (await page.context().cookies()).find((c) => c.name === "nigraan_csrf")?.value ?? "";
    const made = await page.request.post("/api/v1/admin/users", {
      headers: { "X-CSRF-Token": csrf },
      data: { email, full_name: "Kamran Shah", role: "SECURITY_COMMAND", password: first },
    });
    expect(made.status(), await made.text()).toBe(201);
    const account = await made.json();

    try {
      const theirs = await browser.newContext({ ...fresh, viewport: { width: 1280, height: 720 } });
      const person = await theirs.newPage();
      await person.goto("/login");
      await person.getByLabel("Email").fill(email);
      await person.getByLabel("Password", { exact: true }).fill(first);
      await person.getByRole("button", { name: /sign in/i }).click();
      await expect(person).toHaveURL(/\/sign-in\/authenticator$/, { timeout: SIGN_IN_TIMEOUT });

      // The key, drawn as a QR code in the page and written out to type or copy.
      await expect(person).toHaveTitle("Set up authenticator · Nigraan");
      await expect(person.getByRole("img", { name: "QR code for your authenticator app" })).toBeVisible();
      const key = ((await person.getByLabel("Authenticator key").textContent()) ?? "").replaceAll(" ", "");
      expect(key).toMatch(/^[A-Z2-7]{32}$/);
      await expect(person.getByRole("button", { name: "Copy key" })).toBeVisible();
      const progress = person.getByRole("list", { name: "Setup progress" });
      await expect(progress.locator("[aria-current=step]")).toHaveText("Scan");
      // No button for the code: the line under the boxes says it is checked on its own.
      await expect(person.getByText("Checked as soon as all six digits are in.")).toBeVisible();
      await expect(person.getByRole("button", { name: "Turn on the authenticator" })).toHaveCount(0);
      // The whole setup, code boxes included, on the first screen.
      await expect(person.getByLabel("Six-digit code")).toBeInViewport();
      await expectAccessible(person);

      // A wrong code is refused (on this account, not the shared administrator's,
      // whose wrong codes would count against every other test), emptied, with
      // the cursor back for the next one.
      await person.getByLabel("Six-digit code").fill("000000");
      await expect(person.getByRole("alert")).toContainText("That code didn't work");
      await expect(person.getByLabel("Six-digit code")).toHaveValue("");
      await expect(person.getByLabel("Six-digit code")).toBeFocused();
      await expect(progress.locator("[aria-current=step]")).toHaveText("Confirm");
      await person.getByLabel("Six-digit code").fill(totpCode(key));

      // The recovery codes, this once.
      const codes = person.getByRole("list", { name: "Recovery codes" }).getByRole("listitem");
      await expect(codes).toHaveCount(10);
      await expect(person).toHaveTitle("Recovery codes · Nigraan");
      await expect(person.getByText("Shown only once.")).toBeVisible();
      await expect(progress.locator("[aria-current=step]")).toHaveText("Save codes");
      await expectAccessible(person);
      // Leaving before they are marked saved asks first; after, it does not.
      const leavingAsks = () =>
        person.evaluate(() => {
          const leaving = new Event("beforeunload", { cancelable: true });
          window.dispatchEvent(leaving);
          return leaving.defaultPrevented;
        });
      expect(await leavingAsks()).toBe(true);
      const continueButton = person.getByRole("button", { name: "Continue" });
      await expect(continueButton).toBeDisabled();
      await person.getByLabel("I have saved these codes").check();
      expect(await leavingAsks()).toBe(false);
      await continueButton.click();

      // An administrator set the password, so it is replaced next (FR-M01-19).
      await expect(person).toHaveURL(/\/change-password$/, { timeout: SIGN_IN_TIMEOUT });
      const chosen = `river-${Date.now()}-kite`;
      await person.getByLabel("Password you were given").fill(first);
      await person.getByLabel("New password", { exact: true }).fill(chosen);
      await person.getByLabel("New password again").fill(chosen);
      await person.getByRole("button", { name: "Save password" }).click();
      await expect(person).toHaveURL(HOME.command, { timeout: SIGN_IN_TIMEOUT });

      // The administrator resets it, for a lost phone.
      await page.goto("/admin/accounts");
      const main = page.getByRole("main");
      const row = main.getByRole("row", { name: new RegExp(email.replaceAll(".", "[.]")) });
      await row.getByRole("button", { name: "Manage Kamran Shah" }).click();
      await page.getByRole("menuitem", { name: "Reset authenticator" }).click();
      await page.getByRole("alertdialog").getByRole("button", { name: "Reset authenticator" }).click();
      await expect(row).toContainText("Authenticator set up at next sign-in");

      // Their open console is signed out, and the next sign-in sets a new one up.
      await expect(person).toHaveURL(/\/login$/, { timeout: 10_000 });
      await person.getByLabel("Email").fill(email);
      await person.getByLabel("Password", { exact: true }).fill(chosen);
      await person.getByRole("button", { name: /sign in/i }).click();
      await expect(person).toHaveURL(/\/sign-in\/authenticator$/, { timeout: SIGN_IN_TIMEOUT });
      await theirs.close();
    } finally {
      await page.request.post(`/api/v1/admin/users/${account.user_id}/deactivate`, {
        headers: { "X-CSRF-Token": csrf },
      });
    }
  });
});

test.describe("session limits", () => {
  test.use(fresh);

  test("a desk role is asked whether it is still there, and signed out when it is not", async ({ page }) => {
    test.setTimeout(120_000);
    await signInThroughTheForm(page, "admin");
    const sid = await sessionIdOf(page.context());
    const now = () => Date.now() / 1000;

    // Fourteen minutes and a little more without activity: the warning is due.
    redis("HSET", `session:${sid}`, "last_active", String(now() - 14 * 60 - 5));
    await page.reload();
    const dialog = page.getByRole("dialog", { name: "Still there?" });
    await expect(dialog).toBeVisible({ timeout: 20_000 });
    await expectAccessible(page, [], ['[role="dialog"]']);

    const reported = page.waitForResponse((r) => r.url().endsWith("/auth/session/activity"));
    await dialog.getByRole("button", { name: "Stay signed in" }).click();
    expect((await reported).status()).toBe(200);
    await expect(dialog).toBeHidden();

    // Past the fifteen minutes: the server has ended it, and the sign-in page says why.
    redis("HSET", `session:${sid}`, "last_active", String(now() - 15 * 60 - 5));
    await page.reload();
    await expect(page).toHaveURL(/\/login$/, { timeout: 20_000 });
    await expect(page.getByText("You were signed out after 15 minutes without activity")).toBeVisible();
  });

  test("every session ends twelve hours after its sign-in, with a notice before", async ({ page }) => {
    test.setTimeout(120_000);
    await signInThroughTheForm(page, "operator");
    const sid = await sessionIdOf(page.context());
    const now = () => Date.now() / 1000;

    redis("HSET", `session:${sid}`, "started_at", String(now() - 12 * 3600 + 4 * 60));
    await page.reload();
    await expect(
      page.getByText(/Your session ends at \d\d:\d\d, twelve hours after you signed in/),
    ).toBeVisible({
      timeout: 20_000,
    });

    redis("HSET", `session:${sid}`, "started_at", String(now() - 12 * 3600 - 5));
    await page.reload();
    await expect(page).toHaveURL(/\/login$/, { timeout: 20_000 });
    await expect(page.getByText("Your session reached its 12-hour limit")).toBeVisible();
  });
});
