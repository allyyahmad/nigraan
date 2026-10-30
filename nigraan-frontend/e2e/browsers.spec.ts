import { expectAccessible } from "./a11y";
import { expect, needsStack, test } from "./fixtures";

/**
 * F9's cross-browser pass at 1280×720: the screens each role meets first, in
 * Chrome, Firefox and Edge (`CROSS_BROWSER=1 npx playwright test
 * e2e/browsers.spec.ts`; CI installs Chromium alone). Rendering and the first interaction, not every journey:
 * the journeys themselves run in Chrome. Needs `make demo` for the signed-in
 * screens.
 */

test("sign-in and the project page", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await expectAccessible(page);
  await page.goto("/project");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("img").first()).toBeVisible();
});

test.describe("as the operator", () => {
  needsStack();
  test.use({ account: "operator" });
  test("the console: cameras and the queue", async ({ page }) => {
    await page.goto("/operator");
    await expect(page.getByRole("region", { name: "Cameras" })).toBeVisible();
    await expect(page.getByRole("complementary", { name: "Alerts" }).getByRole("option").first()).toBeVisible(
      {
        timeout: 30_000,
      },
    );
    await page.locator("body").press("j");
    await expect(page.getByRole("region", { name: "Decision", exact: true })).toBeVisible();
  });
});

test.describe("as security command", () => {
  needsStack();
  test.use({ account: "command" });
  test("the map draws from the estate's tiles", async ({ page }) => {
    const tiles: string[] = [];
    page.on("response", (r) => {
      if (r.url().includes("/tiles/estate/") && r.ok()) tiles.push(r.url());
    });
    await page.goto("/command");
    await expect(page.getByRole("region", { name: "Estate map" })).toBeVisible();
    await expect.poll(() => tiles.length).toBeGreaterThan(0);
  });
  test("the review and an incident's record", async ({ page }) => {
    await page.goto("/analytics");
    await expect(
      page.getByRole("region", { name: "Heatmap" }).locator("path.nigraan-heat").first(),
    ).toBeVisible({
      timeout: 30_000,
    });
    const latest = (await (await page.request.get("/api/v1/incidents?page_size=1")).json()) as {
      items: { incident_id: string }[];
    };
    await page.goto(`/incidents/${latest.items[0].incident_id}`);
    await expect(page.getByRole("tablist", { name: "The incident's record" })).toBeVisible();
  });
});
