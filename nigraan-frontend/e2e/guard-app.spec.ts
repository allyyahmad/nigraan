import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { API, PASSWORD, candidateCodes, publishDetection, sql } from "./fixtures";

/**
 * The guard app (F3, scene 5; FR-M11-01 to -06, -10, -11, FR-M01-11), on its
 * browser build at a phone's size: `pnpm -C nigraan-mobile web` with
 * `EXPO_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1`.
 *
 * A detection is verified and dispatched to the guard on duty, as the console
 * does it; the assignment reaches the phone over the LAN socket within
 * FR-M06-12's ten seconds, and the guard accepts, arrives and resolves it with
 * what they found. Urdu from the first screen, right to left; the lock after
 * five idle minutes, opened by the password. The fingerprint, push and the GPS
 * of a real handset are the phone check in `FRONTEND_PLAN.md` §12.
 *
 * Skips where the app or the API is not running.
 */

const APP = process.env.NIGRAAN_GUARD_APP ?? "http://localhost:8081";
const GUARD = "guard@nigraan.example";

test.use({
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  isMobile: true,
  geolocation: { latitude: 33.6849, longitude: 73.0479 },
  permissions: ["geolocation"],
});

test.beforeEach(async ({ request }) => {
  const up = async (url: string) =>
    request
      .get(url, { timeout: 5000 })
      .then((r) => r.ok())
      .catch(() => false);
  test.skip(!(await up(API.replace("/api/v1", "/health"))), "no API; run make demo");
  test.skip(!(await up(APP)), `no guard app at ${APP}`);
});

async function signIn(page: Page): Promise<void> {
  await page.goto(APP);
  await page.getByLabel("Email").fill(GUARD);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Imran Shah").first()).toBeVisible({ timeout: 60_000 });
}

async function bearer(request: APIRequestContext, email: string): Promise<Record<string, string>> {
  const r = await request.post(`${API}/auth/login`, { data: { email, password: PASSWORD }, timeout: 60_000 });
  expect(r.ok(), `signing in ${email}`).toBe(true);
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

/** As the console does it: a detection on a camera, verified, and dispatched to this guard. */
async function dispatchToGuard(
  request: APIRequestContext,
  cameraName: string,
): Promise<{ incidentId: string; operator: Record<string, string>; dispatched: number }> {
  const operator = await bearer(request, "operator@nigraan.example");
  const cameras = (await (await request.get(`${API}/cameras`, { headers: operator })).json()) as {
    camera_id: string;
    name: string;
  }[];
  const camera = cameras.find((c) => c.name === cameraName)!;
  const before = new Date();
  publishDetection(camera.camera_id, "ROBBERY");
  let incidentId = "";
  await expect
    .poll(
      async () => {
        const r = await request.get(`${API}/incidents`, {
          headers: operator,
          params: {
            camera_id: camera.camera_id,
            order: "recent",
            page_size: "1",
            status: "PENDING_VERIFICATION",
          },
        });
        const item = (await r.json()).items[0];
        if (item && new Date(item.detection_time) >= new Date(before.getTime() - 5000))
          incidentId = item.incident_id;
        return incidentId;
      },
      { timeout: 60_000 },
    )
    .not.toBe("");
  const move = (body: Record<string, unknown>) =>
    request.post(`${API}/incidents/${incidentId}/transitions`, {
      headers: operator,
      data: { ...body, client_action_id: crypto.randomUUID() },
      timeout: 60_000,
    });
  expect((await move({ to: "VERIFIED" })).ok()).toBe(true);
  const guards = (await (await request.get(`${API}/guards/on-duty`, { headers: operator })).json()) as {
    user_id: string;
    full_name: string;
  }[];
  const imran = guards.find((g) => g.full_name === "Imran Shah")!;
  // From the moment the dispatch is committed, which is when the server
  // answers; the request's own time is logged beside it.
  const asked = Date.now();
  expect((await move({ to: "DISPATCHED", guard_id: imran.user_id })).ok()).toBe(true);
  const dispatched = Date.now();
  console.log(`dispatch request: ${dispatched - asked} ms`);
  return { incidentId, operator, dispatched };
}

/**
 * After a journey opens its own assignment, any other that arrives (a live
 * estate's 90-second sweep assigns this guard what nobody dispatched, B27) is
 * set aside with *Later*, as a guard busy on one would.
 */
async function setAsideOtherArrivals(page: Page): Promise<void> {
  await page.addLocatorHandler(page.getByTestId("arrival"), async (sheet) => {
    await sheet.getByRole("button", { name: "Later" }).click();
  });
}

async function onDuty(page: Page): Promise<void> {
  await expect(page.getByText("Connected")).toBeVisible({ timeout: 30_000 });
  const goOn = page.getByRole("button", { name: "Go on duty" });
  if (await goOn.isVisible()) await goOn.click();
  await expect(page.getByRole("button", { name: "Go off duty" })).toBeVisible({ timeout: 30_000 });
}

test("a dispatch reaches the guard within ten seconds, and is accepted, reached and resolved", async ({
  page,
  request,
}) => {
  test.setTimeout(300_000);
  await signIn(page);
  await onDuty(page);
  await page.screenshot({ path: "test-results/guard-home.png" });

  const { incidentId, operator, dispatched } = await dispatchToGuard(request, "Children's park");

  const arrival = page.getByTestId("arrival");
  await expect(arrival).toBeVisible({ timeout: 30_000 });
  const tookMs = Date.now() - dispatched;
  test.info().annotations.push({ type: "dispatch to phone", description: `${tookMs} ms` });
  console.log(`dispatch to phone: ${tookMs} ms`);
  expect(tookMs, "FR-M06-12: on the phone within ten seconds of the dispatch").toBeLessThan(10_000);
  await expect(arrival).toContainText("Robbery");
  await expect(arrival).toContainText("Children's park");
  await page.screenshot({ path: "test-results/guard-arrival.png" });

  await arrival.getByRole("button", { name: "Open" }).click();
  await setAsideOtherArrivals(page);
  await page.getByRole("button", { name: "Accept" }).click();
  // Each step says where it is (FR-M11-09).
  await expect(page.getByText("Accept: Sent")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "I am on scene" }).click();
  await page.getByRole("button", { name: "Resolve" }).click();
  await page.getByRole("radio", { name: "Nothing there" }).click();
  await page.screenshot({ path: "test-results/guard-resolve.png" });
  await page.getByRole("button", { name: "Resolve" }).click();
  await expect(page.getByRole("button", { name: "Go off duty" })).toBeVisible({ timeout: 60_000 });

  // The phone moves on as soon as the step is kept; the outbox sends it a
  // moment later (FR-M11-08), so the server is asked until it has it.
  await expect
    .poll(
      async () =>
        (await (await request.get(`${API}/incidents/${incidentId}`, { headers: operator })).json()).status,
      { timeout: 30_000 },
    )
    .toBe("RESOLVED");
  const detail = await (await request.get(`${API}/incidents/${incidentId}`, { headers: operator })).json();
  expect(detail.guard_outcome).toBe("NOTHING_FOUND");
});

test("Urdu from the first screen, laid out right to left", async ({ page }) => {
  await page.goto(APP);
  await page.getByRole("radio", { name: "اردو" }).click();
  const submit = page.getByRole("button", { name: "سائن اِن کریں" });
  await expect(submit).toBeVisible();
  // Right to left: the language row starts from the right, so English, first
  // in the row, now sits to the right of Urdu. (A text field's own computed
  // direction says nothing: react-native-web gives each one `dir="auto"`.)
  const english = await page.getByRole("radio", { name: "English" }).boundingBox();
  const urdu = await page.getByRole("radio", { name: "اردو" }).boundingBox();
  expect(english!.x).toBeGreaterThan(urdu!.x);
  await page.screenshot({ path: "test-results/guard-urdu.png" });
  await page.getByRole("radio", { name: "English" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
});

test("five idle minutes lock the app, and the password opens it", async ({ page }) => {
  test.setTimeout(240_000);
  await page.clock.install();
  await signIn(page);
  await page.clock.fastForward("05:30");
  const lock = page.getByTestId("lock-screen");
  await expect(lock).toBeVisible();
  await expect(lock).toContainText("Locked after five minutes without use.");
  await page.screenshot({ path: "test-results/guard-locked.png" });
  await lock.getByLabel("Password").fill(PASSWORD);
  await lock.getByRole("button", { name: "Sign in" }).click();
  await expect(lock).toBeHidden({ timeout: 60_000 });
});

test("offline, a step is kept and says so, and is sent within 30 s of the connection returning", async ({
  page,
  context,
  request,
}) => {
  test.setTimeout(300_000);
  await signIn(page);
  await onDuty(page);
  const { incidentId, operator } = await dispatchToGuard(request, "Main gate exit");
  const arrival = page.getByTestId("arrival");
  await expect(arrival).toBeVisible({ timeout: 30_000 });
  await arrival.getByRole("button", { name: "Open" }).click();
  await setAsideOtherArrivals(page);
  await expect(page.getByRole("button", { name: "Accept" })).toBeVisible();

  // The phone loses the estate's network.
  await context.setOffline(true);
  await page.getByRole("button", { name: "Accept" }).click();
  // The screen moves on at once, and says the step has not gone (FR-M11-09).
  await expect(page.getByRole("button", { name: "I am on scene" })).toBeVisible();
  // On the step, and in the home tab's "Not yet sent" beneath it.
  await expect(page.getByText("Accept: Waiting for the connection").filter({ visible: true })).toBeVisible();
  await page.screenshot({ path: "test-results/guard-offline.png" });
  await page.reload().catch(() => undefined);

  // Back online: sent within FR-M11-08's 30 seconds, once and only once.
  const back = Date.now();
  await context.setOffline(false);
  await page.goto(APP);
  await expect
    .poll(
      async () =>
        (await (await request.get(`${API}/incidents/${incidentId}`, { headers: operator })).json()).status,
      { timeout: 30_000 },
    )
    .toBe("ACKNOWLEDGED");
  console.log(`offline step reconciled ${Date.now() - back} ms after the connection returned`);
  const events = (await (
    await request.get(`${API}/incidents/${incidentId}/events`, { headers: operator })
  ).json()) as { new_status: string }[];
  expect(events.filter((e) => e.new_status === "ACKNOWLEDGED")).toHaveLength(1);
});

test("a colleague's panic reaches the phone, and says who and where", async ({ page, request }) => {
  test.setTimeout(300_000);
  await signIn(page);
  await onDuty(page);

  // Two more guards: one presses panic, one stands nearer the camera and is
  // sent, so this phone is told as a colleague, not dispatched (FR-M11-07a).
  let admin: Record<string, string> | null = null;
  for await (const code of candidateCodes()) {
    const r = await request.post(`${API}/auth/login`, {
      data: { email: "admin@nigraan.example", password: PASSWORD, totp_code: code },
      timeout: 60_000,
    });
    if (r.ok()) {
      admin = { Authorization: `Bearer ${(await r.json()).access_token}` };
      break;
    }
  }
  expect(admin).not.toBeNull();
  const made: { id: string; email: string; password: string }[] = [];
  try {
    for (const name of ["Panic Presser", "Nearer Guard"]) {
      const email = `e2e-${name.split(" ")[0].toLowerCase()}-${Date.now().toString(36)}@nigraan.example`;
      const password = `e2e-${Date.now().toString(36)}-guard-7`;
      const r = await request.post(`${API}/admin/users`, {
        headers: admin!,
        data: { email, full_name: name, role: "FIELD_GUARD", password },
      });
      expect(r.status(), await r.text()).toBe(201);
      const body = await r.json();
      made.push({ id: body.user_id ?? body.user.user_id, email, password });
    }
    const [presser, nearer] = made;
    // Ready to use at once, and the nearer one on duty beside the camera.
    sql(`UPDATE users SET must_change_password = false WHERE user_id IN ('${presser.id}', '${nearer.id}')`);
    sql(
      `UPDATE users SET duty_status = 'ON_DUTY', last_lat = 33.6852, last_lng = 73.0492, last_position_at = now() WHERE user_id = '${nearer.id}'`,
    );
    const login = await request.post(`${API}/auth/login`, {
      data: { email: presser.email, password: presser.password },
      timeout: 60_000,
    });
    expect(login.ok(), await login.text()).toBe(true);
    const pressed = await request.post(`${API}/guards/me/panic`, {
      headers: { Authorization: `Bearer ${(await login.json()).access_token}` },
      data: { lat: 33.6852, lng: 73.0492, client_action_id: crypto.randomUUID() },
      timeout: 60_000,
    });
    expect(pressed.status(), await pressed.text()).toBe(201);

    const help = page.getByTestId("help-alert");
    await expect(help).toBeVisible({ timeout: 30_000 });
    await expect(help).toContainText("A guard needs help");
    await expect(help).toContainText("Panic Presser pressed panic.");
    await page.screenshot({ path: "test-results/guard-help.png" });
    await help.getByRole("button", { name: "OK" }).click();
    await expect(help).toBeHidden();
  } finally {
    for (const g of made) {
      sql(`UPDATE users SET duty_status = 'OFF_DUTY', is_active = false WHERE user_id = '${g.id}'`);
    }
  }
});

test("history: all, open and closed, and searched", async ({ page }) => {
  test.setTimeout(240_000);
  await signIn(page);
  await page.goto(`${APP}/history`);
  const tabs = page.getByRole("tablist");
  await expect(tabs.getByRole("tab", { name: "Closed" })).toBeVisible();
  await tabs.getByRole("tab", { name: "Closed" }).click();
  await expect(
    page.getByRole("button", { name: /Resolved|Returned to the control room|Called off/ }).first(),
  ).toBeVisible({
    timeout: 30_000,
  });
  await page.getByLabel("Search what or where").fill("Street 4 junction");
  const rows = page.getByRole("button", { name: /Street 4 junction/ });
  await expect(rows.first()).toBeVisible();
  // Every row left names that place.
  const labels = await page
    .locator('[role="button"][aria-label*=", "]')
    .filter({ visible: true })
    .evaluateAll((els) => els.map((e) => e.getAttribute("aria-label") ?? ""));
  expect(labels.length).toBeGreaterThan(0);
  expect(labels.every((l) => l.includes("Street 4 junction"))).toBe(true);
});
