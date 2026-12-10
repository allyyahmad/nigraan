import { expectAccessible } from "./a11y";
import { expect, needsStack, publishDetection, test } from "./fixtures";

/**
 * The command console (F3, scene 4; FR-M08-01 to -04).
 *
 * The estate draws from the console's own tiles, with no request leaving for
 * an outside tile server; the counts are the server's totals; a detection
 * arrives as a pin on its camera; choosing the pin opens the incident, and
 * verifying it offers the nearest guard on duty, already chosen, to dispatch.
 * Once by mouse, once by keyboard alone.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();
test.use({ account: "command" });

type Page = import("@playwright/test").Page;

async function cameraId(page: Page, name: string): Promise<string> {
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as {
    camera_id: string;
    name: string;
  }[];
  return cameras.find((c) => c.name === name)!.camera_id;
}

async function total(page: Page, statuses: string[], priorities: string[] = []): Promise<number> {
  const query = [...statuses.map((s) => `status=${s}`), ...priorities.map((p) => `priority=${p}`)].join("&");
  const body = (await (await page.request.get(`/api/v1/incidents?${query}&page_size=1`)).json()) as {
    total: number;
  };
  return body.total;
}

test("the map draws from its own tiles, counts from the server, and a pin dispatches by mouse", async ({
  page,
}) => {
  test.setTimeout(240_000);
  const outside: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (!["localhost", "127.0.0.1"].includes(url.hostname)) outside.push(r.url());
  });
  const tiles: string[] = [];
  page.on("response", (r) => {
    if (r.url().includes("/tiles/estate/") && r.ok()) tiles.push(r.url());
  });

  await page.goto("/command");
  const map = page.getByRole("region", { name: "Estate map" });
  await expect(map).toBeVisible();
  await expect.poll(() => tiles.length, { message: "the estate's own tiles load" }).toBeGreaterThan(0);
  await expect(page.getByRole("list", { name: "Map key" })).toContainText("Guard dispatched");

  // As the console counts it: LOW is logged, never shown (D66).
  const pending = await total(page, ["PENDING_VERIFICATION"], ["CRITICAL", "HIGH", "MEDIUM"]);
  await expect(page.getByText(/awaiting a decision/)).toContainText(pending.toLocaleString());
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
  await expectAccessible(page, [], ["main"]);
  await page.screenshot({ path: "test-results/command-map.png" });

  // A detection on a camera, then its pin.
  const camera = await cameraId(page, "Children's park");
  publishDetection(camera, "ROBBERY");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  await expect(
    alerts.getByRole("option").filter({ hasText: "Robbery" }).filter({ hasText: "Children's park" }).first(),
  ).toBeVisible({ timeout: 15_000 });
  const banner = page.getByRole("alert", { name: "High alert: Robbery at Children's park" });
  await expect(banner).toBeVisible();
  await banner.getByRole("button", { name: "Later" }).click();

  const pin = map.getByRole("button", { name: /^Children's park: \d+ open/ });
  await pin.click();
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision).toBeVisible();
  await expect(decision).toContainText("Children's park");

  // The pin opens the camera's most urgent incident, which may be an older
  // one; the new robbery is chosen from the queue to be sure of the row.
  await decision.getByRole("button", { name: /Close the decision/ }).click();
  await alerts
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "Children's park" })
    .first()
    .click();
  await decision.getByRole("button", { name: /^Verify/ }).click();
  await decision.getByRole("button", { name: "Confirm verify" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Verified: Robbery at Children's park." }),
  ).toBeVisible();

  const guards = decision.getByRole("radiogroup", { name: "Guards on duty" });
  await expect(guards.getByRole("radio").first()).toBeChecked();
  await expect(guards).toContainText("nearest");
  await decision.getByRole("button", { name: "Dispatch" }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Dispatched to / })).toBeVisible({
    // A dispatch also queues the guard's notifications; on a loaded machine
    // it has taken longer than the default wait.
    timeout: 60_000,
  });
  await expect(map.getByRole("button", { name: /^Children's park: .*guard dispatched/ })).toBeVisible({
    timeout: 15_000,
  });

  expect(outside, "nothing leaves for an outside server").toEqual([]);
});

test("the same, by keyboard alone", async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto("/command");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
  const camera = await cameraId(page, "Street 4 junction");
  publishDetection(camera, "ROBBERY");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  const row = alerts
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "Street 4 junction" })
    .first();
  await expect(row).toBeVisible({ timeout: 15_000 });

  // J from nothing chosen opens the first row; each press after, the next.
  const options = await alerts.getByRole("option").allTextContents();
  const at = options.findIndex((t) => t.includes("Robbery") && t.includes("Street 4 junction"));
  for (let i = 0; i <= at; i++) await page.keyboard.press("j");
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision.getByRole("heading", { name: "Robbery at Street 4 junction" })).toBeVisible();
  await expect(decision.getByRole("button", { name: /^Verify/ })).toBeVisible();
  await page.keyboard.press("v");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("status").filter({ hasText: "Verified: Robbery at Street 4 junction." }),
  ).toBeVisible();

  const dispatch = decision.getByRole("button", { name: "Dispatch" });
  // Enabled once the nearest guard is found and chosen; focus does not land
  // on a disabled button.
  await expect(dispatch).toBeEnabled({ timeout: 30_000 });
  await dispatch.focus();
  await expect(dispatch).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: /^Dispatched to / })).toBeVisible({
    // A dispatch also queues the guard's notifications; on a loaded machine
    // it has taken longer than the default wait.
    timeout: 60_000,
  });
});

test("guards on duty are drawn where they last reported", async ({ page }) => {
  const guards = (await (await page.request.get("/api/v1/guards/on-duty")).json()) as {
    full_name: string;
    lat: number | null;
  }[];
  test.skip(!guards.some((g) => g.lat !== null), "no guard on duty with a position");
  await page.goto("/command");
  const placed = guards.find((g) => g.lat !== null)!;
  await expect(
    page
      .getByRole("region", { name: "Estate map" })
      .getByRole("button", { name: new RegExp(`^${placed.full_name}`) }),
  ).toBeVisible();
});
