import { expect, needsStack, signInThroughTheForm, test } from "./fixtures";

/**
 * The web session end to end, in a real browser against the running stack
 * (B1, NFR-SEC-4, FR-M01-09). This is F1's exit criterion in miniature:
 * sign in, land on the role's home, survive a reload, sign out.
 *
 * Needs `make demo`; skips, saying so, where there is no API (CI has none).
 * The dev server proxies `/api` and `/socket.io` to it, as in development.
 * Each test that changes the session signs in for itself, so a reload's
 * refresh or a sign-out never touches the session another test reuses.
 */

needsStack();

test("signing in lands on the role's home, with the tokens out of script's reach", async ({
  page,
  context,
}) => {
  await signInThroughTheForm(page, "operator");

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

test.describe("signed in already", () => {
  test.use({ account: "operator" });

  test("the live socket opens on the session cookie", async ({ page }) => {
    const socket = page.waitForEvent("websocket", (ws) => ws.url().includes("/socket.io/"));
    await page.goto("/operator");
    await expect(page).toHaveURL(/\/operator$/);
    const ws = await socket;
    // A refused handshake closes at once; an accepted one stays open.
    await page.waitForTimeout(1500);
    expect(ws.isClosed()).toBe(false);
  });
});

test("a reload keeps the session, and so does an expired access cookie", async ({ page, context }) => {
  await signInThroughTheForm(page, "operator");

  await page.reload();
  await expect(page).toHaveURL(/\/operator$/);
  // Let the restored page settle first. Its socket connects a moment later and
  // refetches the header's data; with the access cookie already gone, those
  // requests start a refresh, and the reload below would cut that refresh off
  // after the server had rotated the token, leaving the page the old one.
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live");
  await page.waitForLoadState("networkidle");

  // As if fifteen minutes had passed: the access cookie is gone, the refresh
  // cookie is not. The page must restore the session with one refresh, which
  // needs the CSRF token it can only read from the cookie after a reload.
  await context.clearCookies({ name: "nigraan_access" });
  const refreshed = page.waitForResponse((r) => r.url().endsWith("/auth/session/refresh"));
  await page.reload();
  expect((await refreshed).status()).toBe(200);
  await expect(page).toHaveURL(/\/operator$/);
});

test("a refresh whose answer never arrived does not sign the page out (B17)", async ({ page, context }) => {
  await signInThroughTheForm(page, "operator");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live");
  await page.waitForLoadState("networkidle");

  const cookie = async (name: string) => (await context.cookies()).find((c) => c.name === name);
  const refresh = () =>
    page.evaluate(() => {
      const csrf = document.cookie.match(/nigraan_csrf=([^;]+)/)?.[1] ?? "";
      return fetch("/api/v1/auth/session/refresh", {
        method: "POST",
        headers: { "X-CSRF-Token": csrf },
      }).then((r) => r.status);
    });

  // The server answers a refresh and rotates the token, but the browser never
  // keeps the answer, as when the page reloads or the connection drops
  // mid-refresh: it is left holding the old token.
  const before = (await cookie("nigraan_refresh"))!;
  expect(await refresh()).toBe(200);
  const successor = (await cookie("nigraan_refresh"))!.value;
  await context.addCookies([before]);

  // The old token again, inside the grace window: the same successor comes
  // back, and the page stays signed in through a reload.
  expect(await refresh()).toBe(200);
  expect((await cookie("nigraan_refresh"))!.value).toBe(successor);
  await page.reload();
  await expect(page).toHaveURL(/\/operator$/);
});

test("signing out revokes the session on the server", async ({ page, context }) => {
  await signInThroughTheForm(page, "operator");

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
