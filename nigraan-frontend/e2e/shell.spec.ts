import { expect, test, type Page } from "@playwright/test";

import { expectAccessible } from "./a11y";

/**
 * The app shell (F1): the system-status header (FR-M07-11), navigation by role
 * (FR-M01-02), and the persistent banners (FR-M07-11's partition banner,
 * NFR-PART-3; FR-M06-11's failed notifications, NFR-REL-4; FR-M06-04b's
 * incidents with no guard to dispatch).
 *
 * The banner conditions are produced by answering three API calls in the test
 * rather than by cutting the internet or corrupting real incidents; the server
 * side of each (B12's probe, B13's filters) has its own tests against the stack.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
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

async function signIn(page: Page, who: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`${who}@nigraan.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
}

test("the header shows the connection, the pending count, the time and who is signed in", async ({
  page,
}) => {
  await signIn(page, "operator");
  await expect(page).toHaveURL(/\/operator$/);
  const header = page.getByRole("banner", { name: "System status" });

  await expect(header.getByRole("status")).toHaveText("Live");
  await expect(header).toContainText(/Pending \d+/);
  await expect(header.locator("time")).toHaveText(/^\d{2}:\d{2}:\d{2}$/);
  await expect(header).toContainText("Ayesha Khan · Operator");
  await expect(header.getByRole("link", { name: "Console" })).toHaveAttribute("aria-current", "page");

  // Live uplink on this stack: no partition banner.
  await expect(page.getByText("Internet link down")).toHaveCount(0);
  await expectAccessible(page, [], ['header[aria-label="System status"]']);
});

test("navigation and route guards follow the role", async ({ page }) => {
  await signIn(page, "command");
  await expect(page).toHaveURL(/\/command$/);
  const nav = page.getByRole("navigation", { name: "Screens" });
  await expect(nav.getByRole("link")).toHaveText(["Command", "Analytics"]);

  // A screen this role may not open sends it home rather than showing it.
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/command$/);
  await page.goto("/operator");
  await expect(page).toHaveURL(/\/command$/);
});

/**
 * Answer a banner's incident query with `total` of the stack's real incidents,
 * so the banner names real cameras and times.
 */
async function flagged(page: Page, flag: string, total: number) {
  const matches = (url: URL) => url.pathname === "/api/v1/incidents" && url.searchParams.get(flag) === "true";
  await page.route(matches, async (route) => {
    const url = new URL(route.request().url());
    url.searchParams.delete(flag);
    url.searchParams.delete("open");
    const body = await (await route.fetch({ url: url.toString() })).json();
    await route.fulfill({ json: { ...body, total, items: body.items.slice(0, total) } });
  });
}

test("the partition, failed-notification and no-guard banners persist while their condition holds", async ({
  page,
}) => {
  await page.route("**/api/v1/system/status", (route) =>
    route.fulfill({
      json: { uplink: { state: "down", since: "2026-10-15T22:02:00Z", checked_at: "2026-10-15T22:14:00Z" } },
    }),
  );
  await flagged(page, "notification_failed", 2);
  await flagged(page, "unassignable", 1);

  await signIn(page, "operator");
  await expect(page).toHaveURL(/\/operator$/);
  const alerts = page.getByRole("region", { name: "System alerts" });

  await expect(alerts.getByText("Internet link down. Running on the local network.")).toBeVisible();
  await expect(alerts).toContainText("Down since 03:02");
  await expect(alerts.getByText("Notifications failed for 2 incidents")).toBeVisible();
  await expect(alerts.getByText("No on-duty guard to dispatch for 1 incident")).toBeVisible();
  // Each example names the camera and the time it happened.
  await expect(alerts).toContainText(/ at [A-Z][^;.]*, \d{2}:\d{2}/);
  await expect(alerts).not.toContainText("an unknown camera");
  // Each is a standing fact, so there is no way to dismiss it.
  await expect(alerts.getByRole("button", { name: /dismiss|close/i })).toHaveCount(0);
  await expectAccessible(page, [], ['[aria-label="System alerts"]']);
});
