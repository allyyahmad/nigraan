import { type Page } from "@playwright/test";

import { expectAccessible } from "./a11y";
import { expect, needsStack, test } from "./fixtures";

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
 * Needs `make demo`; skips where there is no API (CI has none). None of these
 * is about signing in, so each starts with a session already made.
 */

needsStack();
test.use({ account: "operator" });

test("the header shows the connection, the pending count and the time; the sidebar the screens and who is signed in", async ({
  page,
}) => {
  await page.goto("/operator");
  await expect(page).toHaveURL(/\/operator$/);
  const header = page.getByRole("banner", { name: "System status" });

  await expect(header.getByRole("status")).toHaveText("Live");
  await expect(header).toContainText(/Pending \d+/);
  await expect(header.locator("time")).toHaveText(/^\d{2}:\d{2}:\d{2}$/);
  const screens = page.getByRole("navigation", { name: "Screens" });
  await expect(screens.getByRole("link", { name: "Console" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("complementary", { name: "Sidebar" })).toContainText("Ayesha Khan");
  await expect(page.getByRole("complementary", { name: "Sidebar" })).toContainText("Operator");

  // Live uplink on this stack: no partition banner.
  await expect(page.getByText("Internet link down")).toHaveCount(0);
  await expectAccessible(page, [], ['header[aria-label="System status"]']);
});

test.describe("as security command", () => {
  test.use({ account: "command" });

  test("navigation and route guards follow the role", async ({ page }) => {
    await page.goto("/command");
    await expect(page).toHaveURL(/\/command$/);
    const nav = page.getByRole("navigation", { name: "Screens" });
    await expect(nav.getByRole("link")).toHaveText(["Command", "Analytics", "Assistant", "Status"]);

    // A screen this role may not open sends it home rather than showing it.
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/command$/);
    await page.goto("/operator");
    await expect(page).toHaveURL(/\/command$/);
  });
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

  await page.goto("/operator");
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
