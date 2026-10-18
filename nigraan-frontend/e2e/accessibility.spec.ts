import { expectAccessible } from "./a11y";
import { expect, needsStack, test } from "./fixtures";

/**
 * F9's accessibility audit: every screen each role reaches, whole, against
 * WCAG 2.2 AA with axe, in both themes for the screens people work at for a
 * shift. Earlier phases audited their own screens as built; this audits them
 * together, as they stand now, and unscoped.
 */

type Page = import("@playwright/test").Page;

async function audit(page: Page, path: string, ready: (p: Page) => Promise<void>) {
  await page.goto(path);
  await ready(page);
  await expectAccessible(page);
}

async function lightTheme(page: Page) {
  await page.getByRole("button", { name: "Switch to light mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
}

test("sign-in and the project page", async ({ page }) => {
  await audit(page, "/login", (p) => expect(p.getByRole("button", { name: "Sign in" })).toBeVisible());
  await audit(page, "/project", (p) => expect(p.getByRole("heading", { level: 1 })).toBeVisible());
});

test("nothing moves for someone who has asked for no motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/design");
  const spinner = page.locator(".animate-spin").first();
  await expect(spinner).toBeAttached();
  const motion = await spinner.evaluate((el) => {
    const s = getComputedStyle(el);
    return [s.animationDuration, s.animationIterationCount];
  });
  expect(motion).toEqual(["1e-05s", "1"]);
});

test.describe("the operator's screens", () => {
  needsStack();
  test.use({ account: "operator" });
  test.setTimeout(240_000);

  async function console_(page: Page) {
    await audit(page, "/operator", (p) =>
      expect(p.getByRole("complementary", { name: "Alerts" }).getByRole("option").first()).toBeVisible({
        timeout: 30_000,
      }),
    );
    await page.locator("body").press("j");
    await expect(page.getByRole("region", { name: "Decision", exact: true })).toBeVisible();
    await expectAccessible(page);
  }

  test("the console and a decision", async ({ page }) => {
    await console_(page);
  });

  test("the console and a decision, in the light theme", async ({ page }) => {
    await page.goto("/operator");
    await lightTheme(page);
    await console_(page);
    // Back to dark for the journeys after this one.
    await page.getByRole("button", { name: "Switch to dark mode" }).click();
  });

  test("an incident's record, every tab", async ({ page }) => {
    const latest = (await (await page.request.get("/api/v1/incidents?page_size=1")).json()) as {
      items: { incident_id: string }[];
    };
    await audit(page, `/incidents/${latest.items[0].incident_id}`, (p) =>
      expect(p.getByRole("tablist", { name: "The incident's record" })).toBeVisible(),
    );
    for (const tab of ["Suspect trail", "Response log", "Narration"]) {
      await page.getByRole("tab", { name: tab }).click();
      await expectAccessible(page);
    }
  });

  test("the assistant and status", async ({ page }) => {
    await audit(page, "/assistant", (p) =>
      expect(p.getByRole("heading", { name: "Assistant" })).toBeVisible(),
    );
    await audit(page, "/status", (p) => expect(p.getByRole("heading", { name: "Coverage" })).toBeVisible());
  });
});

test.describe("security command's screens", () => {
  needsStack();
  test.use({ account: "command" });
  test("command map and the review, both tabs", async ({ page }) => {
    test.setTimeout(240_000);
    await audit(page, "/command", (p) => expect(p.getByRole("region", { name: "Estate map" })).toBeVisible());
    await audit(page, "/analytics", (p) =>
      expect(p.getByRole("region", { name: "Heatmap" }).locator("path.nigraan-heat").first()).toBeVisible({
        timeout: 30_000,
      }),
    );
    await page.getByRole("tab", { name: "The AI" }).click();
    await expect(page.getByRole("heading", { name: "Accuracy" })).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page);
  });
});

test.describe("the administrator's screens", () => {
  needsStack();
  test.use({ account: "admin" });
  test("overview, accounts, cameras, zones, AI settings, system, audit log", async ({ page }) => {
    test.setTimeout(300_000);
    const screens: [string, string][] = [
      ["/admin", "Overview"],
      ["/admin/accounts", "Accounts"],
      ["/admin/cameras", "Cameras"],
      ["/admin/zones", "Zones"],
      ["/admin/ai", "AI settings"],
      ["/admin/system", "System"],
      ["/admin/audit", "Audit log"],
    ];
    for (const [path, heading] of screens) {
      await audit(page, path, (p) =>
        expect(p.getByRole("heading", { level: 1, name: heading })).toBeVisible(),
      );
    }
  });
});
