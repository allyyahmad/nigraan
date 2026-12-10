import { expect, needsStack, PASSWORD, publishDetection, test } from "./fixtures";

/**
 * F3's exit (`FRONTEND_PLAN.md` §6): a detection driven to *resolved*, the
 * control room's half by keyboard alone on the web console and the guard's
 * half on the guard app, with the alert's arrival and the dispatch's arrival
 * on the phone both measured. `DEMO_SCRIPT.md` §6 is this, spoken.
 *
 * Needs `make demo` and the guard app's browser build at `NIGRAAN_GUARD_APP`
 * (default `http://localhost:8081`, see `guard-app.spec.ts`); skips without
 * either.
 */

const APP = process.env.NIGRAAN_GUARD_APP ?? "http://localhost:8081";

needsStack();
test.use({ account: "operator" });

test("a detection is verified and dispatched by keyboard, and resolved on the guard's phone", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(360_000);
  const appUp = await request
    .get(APP, { timeout: 5000 })
    .then((r) => r.ok())
    .catch(() => false);
  test.skip(!appUp, `no guard app at ${APP}`);

  // The guard, on duty, on the phone.
  const phoneContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
    geolocation: { latitude: 33.6849, longitude: 73.0479 },
    permissions: ["geolocation"],
  });
  const phone = await phoneContext.newPage();
  await phone.goto(APP);
  await phone.getByLabel("Email").fill("guard@nigraan.example");
  await phone.getByLabel("Password").fill(PASSWORD);
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByText("Connected")).toBeVisible({ timeout: 60_000 });
  const goOn = phone.getByRole("button", { name: "Go on duty" });
  if (await goOn.isVisible()) await goOn.click();
  await expect(phone.getByRole("button", { name: "Go off duty" })).toBeVisible({ timeout: 30_000 });

  // The operator, at the console, hands off the mouse.
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as {
    camera_id: string;
    name: string;
  }[];
  const camera = cameras.find((c) => c.name === "Street 4 junction")!;
  await page.goto("/operator");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
  publishDetection(camera.camera_id, "ROBBERY");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  const row = alerts
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "Street 4 junction" })
    .first();
  await expect(row).toBeVisible({ timeout: 30_000 });

  await page.locator("body").press("Escape");
  const options = await alerts.getByRole("option").allTextContents();
  const at = options.findIndex((t) => t.includes("Robbery") && t.includes("Street 4 junction"));
  for (let i = 0; i <= at; i++) await page.keyboard.press("j");
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision.getByRole("heading", { name: "Robbery at Street 4 junction" })).toBeVisible();
  await page.keyboard.press("v");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("status").filter({ hasText: "Verified: Robbery at Street 4 junction." }),
  ).toBeVisible({
    timeout: 60_000,
  });
  const dispatch = decision.getByRole("button", { name: "Dispatch" });
  await expect(dispatch).toBeEnabled({ timeout: 30_000 });
  await expect(decision.getByRole("radio", { name: /Imran Shah/ })).toBeChecked();
  // Tab from the chosen guard to Dispatch, as a keyboard user would.
  await decision.getByRole("radio", { name: /Imran Shah/ }).focus();
  await page.keyboard.press("Tab");
  await expect(dispatch).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Dispatched to Imran Shah." })).toBeVisible({
    timeout: 60_000,
  });
  const dispatched = Date.now();
  const latest = (await (
    await page.request.get("/api/v1/incidents", {
      params: { camera_id: camera.camera_id, order: "recent", page_size: "1" },
    })
  ).json()) as { items: { incident_id: string; status: string }[] };
  const incidentId = latest.items[0].incident_id;
  expect(latest.items[0].status).toBe("DISPATCHED");

  // The phone buzzes; the guard goes, and says what they found.
  const arrival = phone.getByTestId("arrival");
  await expect(arrival).toBeVisible({ timeout: 30_000 });
  const tookMs = Date.now() - dispatched;
  console.log(`dispatch to phone: ${tookMs} ms`);
  expect(tookMs, "FR-M06-12").toBeLessThan(10_000);
  await expect(arrival).toContainText("Street 4 junction");
  await arrival.getByRole("button", { name: "Open" }).click();
  // Any other assignment arriving now (the 90 s sweep, B27) is set aside.
  await phone.addLocatorHandler(phone.getByTestId("arrival"), async (sheet) => {
    await sheet.getByRole("button", { name: "Later" }).click();
  });
  await phone.getByRole("button", { name: "Accept" }).click();
  // Each step says where it is (FR-M11-09).
  await expect(phone.getByText("Accept: Sent")).toBeVisible({ timeout: 60_000 });
  await phone.getByRole("button", { name: "I am on scene" }).click();
  await phone.getByRole("button", { name: "Resolve" }).click();
  await phone.getByRole("radio", { name: "A real incident" }).click();
  await phone.getByRole("button", { name: "Resolve" }).click();
  await expect(phone.getByRole("button", { name: "Go off duty" })).toBeVisible({ timeout: 60_000 });

  // It closes everywhere: resolved with what the guard found, and the
  // console's in-progress count, live, is the server's again.
  // The phone moves on as soon as the step is kept; the outbox sends it a
  // moment later (FR-M11-08), so the server is asked until it has it.
  await expect
    .poll(async () => (await (await page.request.get(`/api/v1/incidents/${incidentId}`)).json()).status, {
      timeout: 30_000,
    })
    .toBe("RESOLVED");
  const detail = await (await page.request.get(`/api/v1/incidents/${incidentId}`)).json();
  expect(detail.guard_outcome).toBe("REAL_INCIDENT");
  const inProgress = async () => {
    const r = await page.request.get(
      "/api/v1/incidents?status=VERIFIED&status=DISPATCHED&status=ACKNOWLEDGED&status=ON_SCENE&page_size=1",
    );
    return ((await r.json()) as { total: number }).total;
  };
  await expect
    .poll(
      async () => {
        const heading = await alerts.getByRole("heading", { name: /^In progress/ }).textContent();
        // "In progress 50 of 1,703" when there are more than one page shows,
        // "In progress 3" when they all fit: the total is the last number.
        const total = heading?.match(/([\d,]+)\s*$/)?.[1]?.replace(/,/g, "");
        return total === String(await inProgress());
      },
      { timeout: 30_000 },
    )
    .toBe(true);
  await phoneContext.close();
});
