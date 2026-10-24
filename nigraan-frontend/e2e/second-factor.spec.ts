import type { Browser, Page } from "@playwright/test";

import { expectAccessible } from "./a11y";
import { SIGN_IN_TIMEOUT, expect, needsStack, test, totpCode } from "./fixtures";

/**
 * The code page (F2, scene 3; FR-M01-12), on an account made for the test:
 * its wrong codes count towards a pause, and the shared administrator's must
 * not, or every other journey would wait ten minutes.
 *
 * Six boxes checked the moment the sixth digit is in; a refused code empties
 * them with the cursor back; the count of tries left near the end; a
 * recovery code shown as printed, with its own Verify button, and what is left
 * after one; and a sign-in that ran out, with a way to start again.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();

const fresh = { storageState: { cookies: [], origins: [] } };

/** A security command account with its authenticator set up; its key and recovery codes. */
async function enrolled(page: Page, browser: Browser) {
  const stamp = Date.now();
  const email = `e2e-code-${stamp}@nigraan.example`;
  const password = `kite-${stamp}-first`;
  const csrf = (await page.context().cookies()).find((c) => c.name === "nigraan_csrf")?.value ?? "";
  const made = await page.request.post("/api/v1/admin/users", {
    headers: { "X-CSRF-Token": csrf },
    data: { email, full_name: "Kamran Shah", role: "SECURITY_COMMAND", password },
  });
  expect(made.status(), await made.text()).toBe(201);
  const account = await made.json();

  const setup = await browser.newContext({ ...fresh, viewport: { width: 1280, height: 720 } });
  const person = await setup.newPage();
  await person.goto("/login");
  await person.getByLabel("Email").fill(email);
  await person.getByLabel("Password", { exact: true }).fill(password);
  await person.getByRole("button", { name: /sign in/i }).click();
  await expect(person).toHaveURL(/\/sign-in\/authenticator$/, { timeout: SIGN_IN_TIMEOUT });
  const key = ((await person.getByLabel("Authenticator key").textContent()) ?? "").replaceAll(" ", "");
  await person.getByLabel("Six-digit code").fill(totpCode(key));
  await person.getByRole("button", { name: "Turn on the authenticator" }).click();
  const list = person.getByRole("list", { name: "Recovery codes" }).getByRole("listitem");
  await expect(list).toHaveCount(10);
  const recoveryCodes = (await list.allTextContents()).map((c) => c.trim());
  await setup.close();

  const remove = () =>
    page.request.post(`/api/v1/admin/users/${account.user_id}/deactivate`, {
      headers: { "X-CSRF-Token": csrf },
    });
  return { email, password, recoveryCodes, remove };
}

/** A fresh browser at the code page, signed in with the password. */
async function atTheCodePage(browser: Browser, email: string, password: string) {
  const context = await browser.newContext({ ...fresh, viewport: { width: 1280, height: 720 } });
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/sign-in\/code$/, { timeout: SIGN_IN_TIMEOUT });
  return { context, page };
}

/** Types a code into the boxes and waits for the server's answer: no button is pressed. */
async function typeCode(page: Page, code: string) {
  const [answer] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/auth/session/code"), { timeout: SIGN_IN_TIMEOUT }),
    page.getByLabel("Six-digit code").pressSequentially(code),
  ]);
  return answer;
}

test.describe("the code page", () => {
  test.use({ account: "admin" });

  test("checks six digits at once, with no button, and counts the last tries", async ({ page, browser }) => {
    test.setTimeout(180_000);
    const account = await enrolled(page, browser);
    try {
      const { context, page: code } = await atTheCodePage(browser, account.email, account.password);

      await expect(code).toHaveTitle("Authenticator code · Nigraan");
      await expect(code.getByText("Step 2 of 2 · Authenticator")).toBeVisible();
      // No button for a code: the line under the boxes says it is checked on its own.
      await expect(code.getByText("Checked as soon as all six digits are in.")).toBeVisible();
      await expect(code.getByRole("button", { name: "Verify" })).toHaveCount(0);
      await expect(code.getByLabel("Six-digit code")).toBeFocused();
      await expectAccessible(code);

      // A wrong code, typed: checked on the sixth digit, then emptied with the
      // cursor back for the next one. No count yet: it would be noise.
      const first = await typeCode(code, "000000");
      expect(first.status()).toBe(401);
      const problem = code.getByRole("alert");
      await expect(problem).toContainText("That code didn't work");
      await expect(problem).not.toContainText("tries left");
      await expect(code.getByLabel("Six-digit code")).toHaveValue("");
      await expect(code.getByLabel("Six-digit code")).toBeFocused();
      await expect(code.getByLabel("Six-digit code")).toHaveAttribute("aria-invalid", "true");

      // Typing again clears the refusal; two more wrong codes reach the count.
      await typeCode(code, "000000");
      await typeCode(code, "000000");
      await expect(problem).toContainText("2 tries left, then codes pause for 10 minutes.");
      await expectAccessible(code);

      await context.close();
    } finally {
      await account.remove();
    }
  });

  test("a recovery code is shown as printed, and what is left after one", async ({ page, browser }) => {
    test.setTimeout(180_000);
    const account = await enrolled(page, browser);
    try {
      const { context, page: code } = await atTheCodePage(browser, account.email, account.password);

      await code.getByRole("button", { name: "Lost your phone? Use a recovery code" }).click();
      await expect(code).toHaveTitle("Recovery code · Nigraan");
      const box = code.getByLabel("Recovery code");
      await expect(box).toBeFocused();

      // Capitals and a space, as someone reading it off paper might type it.
      await box.pressSequentially("ABCDE FGHJK");
      await expect(box).toHaveValue("abcde-fghjk");

      await box.fill("");
      await box.pressSequentially(account.recoveryCodes[0].toUpperCase().replace("-", " "));
      await expect(box).toHaveValue(account.recoveryCodes[0]);
      await code.getByRole("button", { name: "Verify" }).click();

      await expect(code.getByRole("heading", { name: "Signed in with a recovery code" })).toBeVisible({
        timeout: SIGN_IN_TIMEOUT,
      });
      await expect(code).toHaveTitle("Signed in · Nigraan");
      await expect(code.getByText("recovery codes left")).toBeVisible();
      await expect(code.getByText("9", { exact: true })).toBeVisible();
      await expect(code.getByText("Running low.")).toHaveCount(0);
      await expectAccessible(code);

      await context.close();
    } finally {
      await account.remove();
    }
  });

  test("a sign-in that ran out says so, with a way to start again", async ({ page, browser }) => {
    test.setTimeout(180_000);
    const account = await enrolled(page, browser);
    try {
      const { context, page: code } = await atTheCodePage(browser, account.email, account.password);

      // The half-finished sign-in's cookie, gone as it would be after its minutes.
      await context.clearCookies({ name: "nigraan_pending" });
      await typeCode(code, "123456");
      await expect(code.getByRole("alert")).toContainText("Sign-in took too long, so it was cancelled.");
      await code.getByRole("button", { name: "Sign in again" }).click();
      await expect(code).toHaveURL(/\/login$/);

      await context.close();
    } finally {
      await account.remove();
    }
  });
});
