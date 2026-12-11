import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import type { Browser, BrowserContext, Page } from "@playwright/test";

import { cardFor, expect, needsStack, PASSWORD, publishDetection, sql, test, type Account } from "./fixtures";

/**
 * The demo's stories, end to end, with every screen involved open at once:
 * the operator's console, security command's console and the guards' phones.
 * Each existing journey proves one screen; these prove the screens agree with
 * each other and with the database as one incident moves through them.
 *
 * 1. A HIGH robbery: verified by the operator, dispatched by command, accepted,
 *    reached and resolved on the guard's phone; then the record, who did each
 *    step, and the analytics count.
 * 2. A dismissal held and undone, made again, and reopened from the day's list.
 * 3. A guard's panic: CRITICAL on both consoles, verified and dispatched by the
 *    system, and the other guard on duty told.
 * 4. A guard who cannot go: the incident returns to the control room and is
 *    sent to the other guard, who takes it.
 * 5. The API restarting mid-shift: the console says so and recovers.
 *
 * Every page in 1 to 4 also fails the story on an uncaught error in the page or
 * a 5xx from the server. Needs `make demo-reset` (or `make demo`), the guard
 * app's browser build on :8081, and works best with the pipeline paused, so
 * live detections do not crowd the queues.
 */

needsStack();
test.describe.configure({ mode: "serial" });

const APP = process.env.NIGRAAN_GUARD_APP ?? "http://localhost:8081";
const SHOTS = process.env.STORY_SHOTS;
const ROOT = fileURLToPath(new URL("../..", import.meta.url));

/** Every screen a story opened, to photograph if it fails. */
const opened: { who: string; page: Page }[] = [];

// eslint-disable-next-line no-empty-pattern -- Playwright reads the fixtures it is given from this pattern
test.afterEach(async ({}, testInfo) => {
  if (testInfo.status !== testInfo.expectedStatus) {
    for (const { who, page } of opened) {
      await page
        .screenshot({ path: testInfo.outputPath(`${who.replace(/\W+/g, "-")}.png`) })
        .catch(() => undefined);
    }
  }
  opened.length = 0;
});

/**
 * A story starts from a known estate: nothing left open on its cameras by an
 * earlier run (a second robbery there sent command to the wrong row), and both
 * guards on duty, not still on scene from the last one.
 */
function tidy(...cameras: string[]): void {
  const names = cameras.map((c) => `'${c.replace(/'/g, "''")}'`).join(", ");
  if (names)
    sql(
      `UPDATE incidents SET status = 'DISMISSED', dismissal_reason = 'OTHER', updated_at = now() ` +
        `WHERE status NOT IN ('RESOLVED', 'DISMISSED') ` +
        `AND camera_id IN (SELECT camera_id FROM cameras WHERE name IN (${names}))`,
    );
  sql(
    `UPDATE users SET duty_status = 'ON_DUTY' ` +
      `WHERE email IN ('guard@nigraan.example', 'guard2@nigraan.example')`,
  );
}

/** What went wrong on a page that no assertion was looking at. */
function watch(page: Page, who: string, faults: string[]): Page {
  opened.push({ who, page });
  page.on("pageerror", (e) => faults.push(`${who}: ${e.message}`));
  page.on("response", (r) => {
    if (r.status() >= 500) faults.push(`${who}: ${r.status()} ${r.request().method()} ${r.url()}`);
  });
  return page;
}

async function shot(page: Page, name: string): Promise<void> {
  if (!SHOTS) return;
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

async function consoleFor(
  browser: Browser,
  sessionFor: (a: Account) => Promise<Awaited<ReturnType<BrowserContext["storageState"]>>>,
  account: Account,
  path: string,
  faults: string[],
): Promise<Page> {
  const context = await browser.newContext({
    storageState: await sessionFor(account),
    viewport: { width: 1600, height: 900 },
  });
  const page = watch(await context.newPage(), account, faults);
  await page.goto(path);
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 60_000,
  });
  return page;
}

/** A guard's phone, signed in and on duty, standing near the gate. */
async function phoneFor(browser: Browser, email: string, name: string, faults: string[]): Promise<Page> {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
    geolocation: { latitude: 33.6849, longitude: 73.0479 },
    permissions: ["geolocation"],
  });
  const page = watch(await context.newPage(), name, faults);
  await page.goto(APP);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  // The duty the server holds, before choosing a button: the home screen shows
  // "off duty" until it has loaded, and a tap in that moment took the guard off.
  const duty = page.waitForResponse(
    (r) => r.url().endsWith("/guards/me/duty") && r.request().method() === "GET" && r.ok(),
    { timeout: 60_000 },
  );
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText(name).first()).toBeVisible({ timeout: 60_000 });
  const held = ((await (await duty).json()) as { duty_status: string }).duty_status;
  await expect(page.getByText("Connected")).toBeVisible({ timeout: 30_000 });
  if (held === "OFF_DUTY") await page.getByRole("button", { name: "Go on duty" }).click();
  await expect(page.getByRole("button", { name: "Go off duty" })).toBeVisible({ timeout: 30_000 });
  return page;
}

/**
 * Another assignment arriving mid-story is set aside, as a guard busy on one
 * would: only a sheet that names a different camera, never one still loading.
 */
async function onlyArrivalsAt(phone: Page, camera: string): Promise<void> {
  const elsewhere = phone
    .getByTestId("arrival")
    .filter({ hasNotText: camera })
    .filter({ hasText: /Main gate|North wall|Children's park|Street 4/ });
  await phone.addLocatorHandler(elsewhere, async (sheet) => {
    await sheet.getByRole("button", { name: "Later" }).click();
  });
}

async function cameraId(page: Page, name: string): Promise<string> {
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as {
    camera_id: string;
    name: string;
  }[];
  return cameras.find((c) => c.name === name)!.camera_id;
}

async function incident(page: Page, id: string): Promise<Record<string, unknown>> {
  return (await page.request.get(`/api/v1/incidents/${id}`)).json();
}

async function events(page: Page, id: string): Promise<{ new_status: string; actor_role: string }[]> {
  return (await page.request.get(`/api/v1/incidents/${id}/events`)).json();
}

/** The incident id behind the decision panel, from its "Full record" link. */
async function openIncidentId(page: Page): Promise<string> {
  const href = await page
    .getByRole("region", { name: "Decision" })
    .getByRole("link", { name: "Full record" })
    .getAttribute("href");
  return href!.split("/").pop()!;
}

test("1. a HIGH robbery is verified, dispatched, and resolved on the guard's phone", async ({
  browser,
  sessionFor,
}) => {
  test.setTimeout(420_000);
  tidy("Main gate exit");
  const faults: string[] = [];
  const operator = await consoleFor(browser, sessionFor, "operator", "/operator", faults);
  const command = await consoleFor(browser, sessionFor, "command", "/command", faults);
  const imran = await phoneFor(browser, "guard@nigraan.example", "Imran Shah", faults);
  await onlyArrivalsAt(imran, "Main gate exit");
  const raisedBefore = (
    (await (await command.request.get("/api/v1/analytics/summary?days=7")).json()) as {
      current: { raised: number };
    }
  ).current.raised;

  publishDetection(await cameraId(operator, "Main gate exit"), "ROBBERY");

  // The operator: the HIGH card, then the decision.
  const card = await cardFor(operator, /^High alert: Robbery at Main gate exit/);
  await shot(operator, "1-01-operator-high-card");
  await card.getByRole("button", { name: "Open" }).click();
  const decision = operator.getByRole("region", { name: "Decision" });
  await expect(decision).toContainText("Main gate exit");
  const id = await openIncidentId(operator);
  await decision.getByRole("button", { name: /^Verify/ }).click();
  await decision.getByRole("button", { name: "Confirm verify" }).click();
  await expect(
    operator.getByRole("status").filter({ hasText: "Verified: Robbery at Main gate exit." }),
  ).toBeVisible();
  expect((await incident(operator, id)).status).toBe("VERIFIED");
  await shot(operator, "1-02-operator-verified");

  // Command: the verified robbery is in progress there, and goes to Imran.
  const inProgress = command
    .getByRole("complementary", { name: "Alerts" })
    .getByRole("listbox", { name: /In progress/ })
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "Main gate exit" })
    .first();
  await expect(inProgress).toBeVisible({ timeout: 20_000 });
  await inProgress.click();
  const commandDecision = command.getByRole("region", { name: "Decision" });
  await commandDecision
    .getByRole("radiogroup", { name: "Guards on duty" })
    .getByRole("radio", { name: /Imran Shah/ })
    .check();
  await shot(command, "1-03-command-dispatch");
  await commandDecision.getByRole("button", { name: "Dispatch" }).click();
  await expect(command.getByRole("status").filter({ hasText: "Dispatched to Imran Shah." })).toBeVisible({
    timeout: 60_000,
  });
  const dispatched = Date.now();

  // The phone: within FR-M06-12's ten seconds, then the guard's three steps.
  const arrival = imran.getByTestId("arrival").filter({ hasText: "Main gate exit" });
  await expect(arrival).toBeVisible({ timeout: 20_000 });
  console.log(`dispatch to phone: ${Date.now() - dispatched} ms`);
  expect(Date.now() - dispatched, "dispatch on the phone, ms").toBeLessThan(10_000);
  await shot(imran, "1-04-phone-arrival");
  await arrival.getByRole("button", { name: "Open" }).click();
  await imran.getByRole("button", { name: "Accept" }).click();
  await imran.getByRole("button", { name: "I am on scene" }).click();
  await shot(imran, "1-05-phone-on-scene");
  await imran.getByRole("button", { name: "Resolve" }).click();
  await imran.getByRole("radio", { name: "A real incident" }).click();
  await imran.getByRole("button", { name: "Resolve" }).click();
  await expect.poll(async () => (await incident(command, id)).status, { timeout: 60_000 }).toBe("RESOLVED");
  expect((await incident(command, id)).guard_outcome).toBe("REAL_INCIDENT");

  // Who did each step, as the record keeps it.
  const steps = await events(command, id);
  const by = (status: string) => steps.find((e) => e.new_status === status)?.actor_role;
  expect(by("VERIFIED")).toBe("OPERATOR");
  expect(by("DISPATCHED")).toBe("SECURITY_COMMAND");
  expect(by("ACKNOWLEDGED")).toBe("FIELD_GUARD");
  expect(by("ON_SCENE")).toBe("FIELD_GUARD");
  expect(by("RESOLVED")).toBe("FIELD_GUARD");

  // The record, as command reads it afterwards.
  await command.goto(`/incidents/${id}`);
  await expect(command.getByRole("heading", { level: 1, name: /Robbery at Main gate exit/ })).toBeVisible({
    timeout: 30_000,
  });
  const summary = command.getByRole("complementary", { name: "Summary" });
  await expect(summary.getByRole("list", { name: "Progress" })).toContainText("Resolved");
  await expect(summary).toContainText("Imran Shah");
  await expect(summary).toContainText("A real incident");
  await command.getByRole("tab", { name: "Response log" }).click();
  await expect(command.getByRole("list", { name: "Every step" }).getByRole("listitem")).toHaveCount(
    steps.length,
  );
  await shot(command, "1-06-record");

  // And the week's count has it.
  const raisedAfter = (
    (await (await command.request.get("/api/v1/analytics/summary?days=7")).json()) as {
      current: { raised: number };
    }
  ).current.raised;
  expect(raisedAfter).toBeGreaterThan(raisedBefore);

  expect(faults, "page errors and server 5xx").toEqual([]);
});

test("2. a dismissal is held and undone, made again, and reopened from the day's list", async ({
  browser,
  sessionFor,
}) => {
  test.setTimeout(300_000);
  tidy("Street 4 junction");
  const faults: string[] = [];
  const operator = await consoleFor(browser, sessionFor, "operator", "/operator", faults);
  publishDetection(await cameraId(operator, "Street 4 junction"), "FIGHTING", "MODEL", 0.72);
  const alerts = operator.getByRole("complementary", { name: "Alerts" });
  const row = alerts
    .getByRole("listbox", { name: /Needs a decision/ })
    .getByRole("option")
    .filter({ hasText: "Fighting" })
    .filter({ hasText: "Street 4 junction" })
    .first();
  await expect(row).toBeVisible({ timeout: 20_000 });
  await row.click();
  const id = await openIncidentId(operator);

  // Dismissed by keyboard, then undone inside the ten seconds.
  await operator.keyboard.press("d");
  await operator.keyboard.press("2");
  await operator.keyboard.press("Enter");
  const strip = operator.getByRole("status").filter({ hasText: "Dismissing Fighting at Street 4 junction" });
  await expect(strip).toBeVisible();
  await shot(operator, "2-01-held");
  await operator.locator("body").press("u");
  await expect(strip).toBeHidden();
  expect((await incident(operator, id)).status).toBe("PENDING_VERIFICATION");

  // Made again and left to go through.
  await row.click();
  await operator.keyboard.press("d");
  await operator.keyboard.press("2");
  await operator.keyboard.press("Enter");
  await expect.poll(async () => (await incident(operator, id)).status, { timeout: 30_000 }).toBe("DISMISSED");
  expect((await incident(operator, id)).dismissal_reason).toBe("CAMERA_ARTEFACT");

  // Reopened from the day's dismissals, with a reason in words.
  await alerts.getByRole("button", { name: "Dismissed in the last day" }).click();
  const dismissed = alerts
    .getByRole("listbox", { name: "Dismissed in the last day" })
    .getByRole("option")
    .filter({ hasText: "Street 4 junction" })
    .first();
  await expect(dismissed).toBeVisible({ timeout: 20_000 });
  await dismissed.click();
  await operator
    .getByRole("region", { name: "Decision" })
    .getByLabel("Why reopen it?")
    .fill("A second look shows a real fight.");
  await shot(operator, "2-02-reopen");
  await operator.getByRole("region", { name: "Decision" }).getByRole("button", { name: "Reopen" }).click();
  await expect
    .poll(async () => (await incident(operator, id)).status, { timeout: 30_000 })
    .toBe("PENDING_VERIFICATION");
  expect(faults, "page errors and server 5xx").toEqual([]);
});

test("3. a guard's panic is CRITICAL on both consoles, dispatched by the system, and the other guard is told", async ({
  browser,
  sessionFor,
}) => {
  test.setTimeout(420_000);
  tidy();
  const faults: string[] = [];
  const operator = await consoleFor(browser, sessionFor, "operator", "/operator", faults);
  const command = await consoleFor(browser, sessionFor, "command", "/command", faults);
  const imran = await phoneFor(browser, "guard@nigraan.example", "Imran Shah", faults);
  const usman = await phoneFor(browser, "guard2@nigraan.example", "Usman Tariq", faults);

  await imran.getByRole("tab", { name: "Panic" }).click();
  await imran.getByRole("button", { name: "Press to raise the alarm" }).click();
  await expect(imran.getByText(/^Sending in [1-5]$/)).toBeVisible();
  await shot(imran, "3-01-panic-counting");
  // Five seconds' countdown, then the server's answer. A panic alone answers in
  // 0.4 to 2.8 s on the demo laptop (measured 2026-12-11); under this story's own
  // load (two consoles with live video, two phones, the pipeline) it took 36 s.
  await expect(imran.getByText(/Alarm raised/)).toBeVisible({ timeout: 60_000 });
  await shot(imran, "3-02-panic-sent");

  // Both consoles: the blocking dialog, verified already.
  for (const [page, name] of [
    [operator, "operator"],
    [command, "command"],
  ] as const) {
    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toBeVisible({ timeout: 30_000 });
    await expect(dialog).toContainText("Critical");
    await shot(page, `3-03-${name}-critical`);
  }
  await operator
    .getByRole("alertdialog")
    .getByRole("button", { name: /Acknowledge/ })
    .click();
  const id = await openIncidentId(operator);
  const raised = await incident(operator, id);
  expect(raised.priority).toBe("CRITICAL");
  expect(raised.source).toBe("PANIC");
  expect(raised.auto_verified).toBe(true);
  expect(["DISPATCHED", "ACKNOWLEDGED", "ON_SCENE"]).toContain(raised.status);

  // Usman: sent to it, or told a colleague needs help.
  await expect(usman.getByTestId("arrival").or(usman.getByTestId("help-alert")).first()).toBeVisible({
    timeout: 30_000,
  });
  await expect(usman.getByTestId("arrival").or(usman.getByTestId("help-alert")).first()).toContainText(
    /Imran Shah|Panic button/,
  );
  await shot(usman, "3-04-other-guard");
  expect(faults, "page errors and server 5xx").toEqual([]);
});

test("4. a guard who cannot go returns it to the control room, and command sends the other guard", async ({
  browser,
  sessionFor,
}) => {
  test.setTimeout(420_000);
  tidy("North wall west");
  const faults: string[] = [];
  const operator = await consoleFor(browser, sessionFor, "operator", "/operator", faults);
  const command = await consoleFor(browser, sessionFor, "command", "/command", faults);
  const imran = await phoneFor(browser, "guard@nigraan.example", "Imran Shah", faults);
  const usman = await phoneFor(browser, "guard2@nigraan.example", "Usman Tariq", faults);
  await onlyArrivalsAt(imran, "North wall west");
  await onlyArrivalsAt(usman, "North wall west");

  publishDetection(await cameraId(operator, "North wall west"), "ROBBERY");
  const card = await cardFor(operator, /^High alert: Robbery at North wall west/);
  await card.getByRole("button", { name: "Open" }).click();
  const id = await openIncidentId(operator);
  const decision = operator.getByRole("region", { name: "Decision" });
  await decision.getByRole("button", { name: /^Verify/ }).click();
  await decision.getByRole("button", { name: "Confirm verify" }).click();
  await decision
    .getByRole("radiogroup", { name: "Guards on duty" })
    .getByRole("radio", { name: /Imran Shah/ })
    .check();
  await decision.getByRole("button", { name: "Dispatch" }).click();
  await expect(operator.getByRole("status").filter({ hasText: "Dispatched to Imran Shah." })).toBeVisible({
    timeout: 60_000,
  });

  // Imran cannot go.
  const toImran = imran.getByTestId("arrival").filter({ hasText: "North wall west" });
  await expect(toImran).toBeVisible({ timeout: 20_000 });
  await toImran.getByRole("button", { name: "Open" }).click();
  await imran.getByRole("button", { name: "Cannot go" }).click();
  await imran.getByRole("radio", { name: "Too far away" }).click();
  await shot(imran, "4-01-cannot-go");
  await imran.getByRole("button", { name: "Return it to the control room" }).click();
  await expect.poll(async () => (await incident(command, id)).status, { timeout: 60_000 }).toBe("VERIFIED");

  // Command sends Usman, who takes it.
  const back = command
    .getByRole("complementary", { name: "Alerts" })
    .getByRole("listbox", { name: /In progress/ })
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "North wall west" })
    .first();
  await expect(back).toBeVisible({ timeout: 30_000 });
  await back.click();
  const commandDecision = command.getByRole("region", { name: "Decision" });
  await commandDecision
    .getByRole("radiogroup", { name: "Guards on duty" })
    .getByRole("radio", { name: /Usman Tariq/ })
    .check();
  await commandDecision.getByRole("button", { name: "Dispatch" }).click();
  await expect(command.getByRole("status").filter({ hasText: "Dispatched to Usman Tariq." })).toBeVisible({
    timeout: 60_000,
  });
  const toUsman = usman.getByTestId("arrival").filter({ hasText: "North wall west" });
  await expect(toUsman).toBeVisible({ timeout: 20_000 });
  await toUsman.getByRole("button", { name: "Open" }).click();
  await usman.getByRole("button", { name: "Accept" }).click();
  await expect
    .poll(async () => (await incident(command, id)).status, { timeout: 60_000 })
    .toBe("ACKNOWLEDGED");
  await shot(usman, "4-02-other-guard-accepted");

  const steps = await events(command, id);
  expect(steps.filter((e) => e.new_status === "DISPATCHED")).toHaveLength(2);
  expect(steps.some((e) => e.new_status === "VERIFIED" && e.actor_role === "FIELD_GUARD")).toBe(true);
  expect(faults, "page errors and server 5xx").toEqual([]);
});

test("5. the API restarting mid-shift: the console says so, and recovers", async ({
  browser,
  sessionFor,
}) => {
  test.setTimeout(300_000);
  // No fault list: errors while the API is down are the point.
  const operator = await consoleFor(browser, sessionFor, "operator", "/operator", []);
  const pill = operator.getByRole("banner", { name: "System status" }).getByRole("status");
  execFileSync("docker", ["compose", "restart", "api"], { cwd: ROOT, encoding: "utf8" });
  await expect(pill).toHaveText("Reconnecting", { timeout: 60_000 });
  await shot(operator, "5-01-reconnecting");
  await expect(pill).toHaveText("Live", { timeout: 120_000 });
  await expect(
    operator
      .getByRole("complementary", { name: "Alerts" })
      .getByRole("heading", { name: /Needs a decision/ }),
  ).toBeVisible();
  await shot(operator, "5-02-live-again");
});
