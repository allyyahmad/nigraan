import { expect, test, type Page } from "@playwright/test";

/**
 * The web session end to end, in a real browser against the running stack
 * (B1, NFR-SEC-4, FR-M01-09). This is F1's exit criterion in miniature:
 * sign in, land on the role's home, survive a reload, sign out.
 *
 * Needs `make demo`; skips, saying so, where there is no API (CI has none).
 * The dev server proxies `/api` and `/socket.io` to it, as in development.
 */

const API_HEALTH = process.env.NIGRAAN_API_HEALTH ?? "http://localhost:8000/health";
const PASSWORD = "nigraan-dev-1234";

let stackUp = false;
test.beforeAll(async ({ request }) => {
  stackUp = await request
    .get(API_HEALTH, { timeout: 3000 })
    .then((r) => r.ok())
    .catch(() => false);
});

test.beforeEach(() => {
  test.skip(!stackUp, `no API at ${API_HEALTH}; run make demo`);
});

async function signIn(page: Page, who = "operator") {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`${who}@nigraan.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
}

test("signing in lands on the role's home, with the tokens out of script's reach", async ({
  page,
  context,
}) => {
  await signIn(page);
  await expect(page).toHaveURL(/\/operator$/);

  const cookies = Object.fromEntries((await context.cookies()).map((c) => [c.name, c]));
  expect(cookies.nigraan_access?.httpOnly).toBe(true);
  expect(cookies.nigraan_access?.sameSite).toBe("Strict");
  expect(cookies.nigraan_refresh?.httpOnly).toBe(true);
  expect(cookies.nigraan_refresh?.path).toBe("/api/v1/auth/session");
  expect(cookies.nigraan_csrf?.httpOnly).toBe(false);

  const visible = await page.evaluate(() => ({
    cookie: document.cookie,
    stored: Object.keys(window.localStorage).join(","),
  }));
  expect(visible.cookie).not.toContain("nigraan_access");
  expect(visible.cookie).not.toContain("nigraan_refresh");
  expect(visible.stored).not.toContain("nigraan.auth");
});

test("the live socket opens on the session cookie", async ({ page }) => {
  const socket = page.waitForEvent("websocket", (ws) => ws.url().includes("/socket.io/"));
  await signIn(page);
  await expect(page).toHaveURL(/\/operator$/);
  const ws = await socket;
  // A refused handshake closes at once; an accepted one stays open.
  await page.waitForTimeout(1500);
  expect(ws.isClosed()).toBe(false);
});

test("a reload keeps the session, and so does an expired access cookie", async ({ page, context }) => {
  await signIn(page);
  await expect(page).toHaveURL(/\/operator$/);

  await page.reload();
  await expect(page).toHaveURL(/\/operator$/);

  // As if fifteen minutes had passed: the access cookie is gone, the refresh
  // cookie is not. The page must restore the session with one refresh, which
  // needs the CSRF token it can only read from the cookie after a reload.
  await context.clearCookies({ name: "nigraan_access" });
  const refreshed = page.waitForResponse((r) => r.url().endsWith("/auth/session/refresh"));
  await page.reload();
  expect((await refreshed).status()).toBe(200);
  await expect(page).toHaveURL(/\/operator$/);
});

test("signing out revokes the session on the server", async ({ page, context }) => {
  await signIn(page);
  await expect(page).toHaveURL(/\/operator$/);

  const signOut = page.waitForRequest((r) => r.url().endsWith("/auth/session") && r.method() === "DELETE");
  await page
    .getByRole("button", { name: /sign out/i })
    .first()
    .click();
  const request = await signOut;
  expect(request.headers()["x-csrf-token"], "the client echoes the CSRF token").toBeTruthy();
  expect((await request.response())?.status()).toBe(204);
  await expect(page).toHaveURL(/\/login$/);

  expect((await context.cookies()).map((c) => c.name)).not.toContain("nigraan_refresh");
  await page.goto("/operator");
  await expect(page).toHaveURL(/\/login$/);
});
