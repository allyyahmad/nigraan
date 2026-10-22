import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { API, expect, needsStack, signInThroughTheForm, test } from "./fixtures";

/**
 * Revocation reaches an open console (FR-M01-13): the server revokes every
 * session for a user, closes their socket, and the page signs out on its own,
 * without anyone touching it.
 *
 * The revocation is a real one, triggered the way an attacker would trigger it:
 * a refresh token that was already rotated is replayed after the 20-second
 * grace window (FR-M01-07), which the server treats as theft. So this test
 * waits about 21 seconds, on purpose.
 *
 * It revokes the society manager, an account no other browser test signs in
 * as: a revocation signs out every session the account has, and run beside
 * another test on a shared account it signed that test out too. The role is
 * immaterial here; the shell and its realtime service are the same for every
 * role. The first test keeps the account to this file.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

const OWNED = "manager";

test("no other browser test signs in as the account this file revokes", () => {
  const dir = test.info().project.testDir;
  const others = readdirSync(dir)
    .filter((file) => file.endsWith(".spec.ts") && file !== "revocation.spec.ts")
    // The account as code uses it: a quoted name (`account: "manager"`) or its
    // email (`manager@...`). Prose naming the role, such as a comment saying why
    // a file does not use it, is not a sign-in.
    .filter((file) => new RegExp(`["'\`]${OWNED}["'\`@]`).test(readFileSync(join(dir, file), "utf8")));
  expect(others, `these specs use "${OWNED}", which revocation.spec.ts revokes`).toEqual([]);
});

test.describe("against the stack", () => {
  needsStack();

  test("a revoked session signs the open console out", async ({ page, context, playwright }) => {
    test.setTimeout(120_000);

    await signInThroughTheForm(page, OWNED);
    await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live");

    // Note the refresh token, then let the page rotate it the way it normally
    // would, so the browser holds the successor and the noted one is superseded.
    const cookies = Object.fromEntries((await context.cookies()).map((c) => [c.name, c.value]));
    const stolen = cookies.nigraan_refresh;
    const csrf = cookies.nigraan_csrf;
    const rotated = await page.evaluate(
      (token) =>
        fetch("/api/v1/auth/session/refresh", { method: "POST", headers: { "X-CSRF-Token": token } }).then(
          (r) => r.status,
        ),
      csrf,
    );
    expect(rotated).toBe(200);

    // After the grace window, replay the superseded token from somewhere else.
    await page.waitForTimeout(21_000);
    const elsewhere = await playwright.request.newContext();
    const replay = await elsewhere.post(`${API}/auth/session/refresh`, {
      headers: { Cookie: `nigraan_refresh=${stolen}; nigraan_csrf=${csrf}`, "X-CSRF-Token": csrf },
    });
    expect(replay.status()).toBe(401);
    await elsewhere.dispose();

    // The server closes the console's socket; the console finds its session gone
    // and signs out, by itself, inside FR-M01-13's five seconds.
    await expect(page).toHaveURL(/\/login$/, { timeout: 5_000 });
  });
});
