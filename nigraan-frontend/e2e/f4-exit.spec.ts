import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { API, PASSWORD, expect, needsStack, publishDetection, test } from "./fixtures";

/**
 * F4's exit (`FRONTEND_PLAN.md` §6): the internet link cut while an incident
 * is open; the partition banner on the console and on the phone; the dispatch
 * still reaching the guard over the estate's own network. `DEMO_SCRIPT.md` §7
 * is this, spoken.
 *
 * **The cut is the probe's view of one.** The uplink probe (B12) is pointed at
 * an address that never answers, which is exactly what it sees when the line
 * is down; the estate's LAN, the API and the phone carry on. The worker, which
 * runs the probe and sends notifications, is swapped for one so configured for
 * the run, and put back after, whatever happens.
 *
 * Needs `make demo` and the guard app's browser build (`guard-app.spec.ts`).
 */

const APP = process.env.NIGRAAN_GUARD_APP ?? "http://localhost:8081";
const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const CUT_WORKER = "nigraan-cut-worker";

function compose(...args: string[]): string {
  return execFileSync("docker", ["compose", ...args], { cwd: ROOT, encoding: "utf8" }).trim();
}

function cutTheLink(): void {
  compose("stop", "worker");
  compose(
    "run",
    "-d",
    "--name",
    CUT_WORKER,
    "-e",
    'UPLINK_PROBE_TARGETS=["10.255.255.1:443"]',
    "-e",
    "UPLINK_PROBE_TIMEOUT_SECONDS=2",
    "worker",
  );
}

function restoreTheLink(): void {
  try {
    execFileSync("docker", ["rm", "-f", CUT_WORKER], { encoding: "utf8" });
  } catch {
    // Not started: nothing to remove.
  }
  compose("start", "worker");
}

needsStack();
test.use({ account: "operator" });

test("with the internet cut, both screens say so and a dispatch still reaches the guard", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(420_000);
  const appUp = await request
    .get(APP, { timeout: 5000 })
    .then((r) => r.ok())
    .catch(() => false);
  test.skip(!appUp, `no guard app at ${APP}`);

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

  await page.goto("/operator");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });

  // An incident is open when the line goes.
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as {
    camera_id: string;
    name: string;
  }[];
  const camera = cameras.find((c) => c.name === "North wall east")!;
  publishDetection(camera.camera_id, "ROBBERY");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  await expect(
    alerts.getByRole("option").filter({ hasText: "Robbery" }).filter({ hasText: "North wall east" }).first(),
  ).toBeVisible({ timeout: 30_000 });

  try {
    cutTheLink();
    // The swapped worker starting, then two failed rounds of 15 s before the
    // probe calls the link down.
    // A state, not an alarm: the partition banner is a polite status.
    const webBanner = page.getByRole("region", { name: "System alerts" }).getByText("Internet link down.");
    await expect(webBanner).toBeVisible({ timeout: 180_000 });
    await expect(phone.getByTestId("partition-banner")).toBeVisible({ timeout: 30_000 });
    await expect(phone.getByTestId("partition-banner")).toContainText("The estate's internet is down.");
    await page.screenshot({ path: "test-results/f4-cut-console.png" });
    await phone.screenshot({ path: "test-results/f4-cut-phone.png" });

    // The decision and the dispatch, over the estate's own network.
    const latest = (await (
      await page.request.get(`/api/v1/incidents?camera_id=${camera.camera_id}&order=recent&page_size=1`)
    ).json()) as { items: { incident_id: string }[] };
    const incidentId = latest.items[0].incident_id;
    const login = await request.post(`${API}/auth/login`, {
      data: { email: "operator@nigraan.example", password: PASSWORD },
      timeout: 60_000,
    });
    const operator = { Authorization: `Bearer ${(await login.json()).access_token}` };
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
    expect((await move({ to: "DISPATCHED", guard_id: imran.user_id })).ok()).toBe(true);
    const dispatched = Date.now();
    const arrival = phone.getByTestId("arrival");
    await expect(arrival).toBeVisible({ timeout: 30_000 });
    const tookMs = Date.now() - dispatched;
    console.log(`dispatch to phone with the internet down: ${tookMs} ms`);
    expect(tookMs, "FR-M06-12 over the LAN (BDR-009)").toBeLessThan(10_000);
    await expect(arrival).toContainText("North wall east");
  } finally {
    restoreTheLink();
    await phoneContext.close();
  }
  // The link back: the console's banner clears by itself.
  await expect(
    page.getByRole("region", { name: "System alerts" }).getByText("Internet link down."),
  ).toBeHidden({
    timeout: 90_000,
  });
});
