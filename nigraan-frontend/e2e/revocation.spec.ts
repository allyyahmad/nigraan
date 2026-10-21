import { expect, test } from "@playwright/test";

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
 * Needs `make demo`; skips where there is no API (CI has none).
 */

const API = process.env.NIGRAAN_API ?? "http://localhost:8000/api/v1";
const PASSWORD = "nigraan-dev-1234";

let stackUp = false;
test.beforeAll(async ({ request }) => {
  stackUp = await request
    .get(API.replace("/api/v1", "/health"), { timeout: 3000 })
    .then((r) => r.ok())
    .catch(() => false);
});

test("a revoked session signs the open console out", async ({ page, context, playwright }) => {
  test.skip(!stackUp, `no API at ${API}; run make demo`);
  test.setTimeout(90_000);

  await page.goto("/login");
  await page.getByLabel("Email").fill("operator@nigraan.example");
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/operator$/);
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
