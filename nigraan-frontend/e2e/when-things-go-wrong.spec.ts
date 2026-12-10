import { API, PASSWORD, candidateCodes, expect, needsStack, publishDetection, test } from "./fixtures";

/**
 * F4, when things go wrong, on the web console (FR-M07-07, FR-M06-13,
 * FR-M06-04, FR-M02-04b, FR-M07-08). The guard app's half is in
 * `guard-app.spec.ts`, the uplink cut in `f4-exit.spec.ts`.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();
test.use({ account: "operator" });

type Page = import("@playwright/test").Page;

async function cameraId(page: Page, name: string): Promise<string> {
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as {
    camera_id: string;
    name: string;
  }[];
  return cameras.find((c) => c.name === name)!.camera_id;
}

async function newest(page: Page, camera: string): Promise<{ incident_id: string; status: string }> {
  const r = await page.request.get(`/api/v1/incidents?camera_id=${camera}&order=recent&page_size=1`);
  return ((await r.json()) as { items: { incident_id: string; status: string }[] }).items[0];
}

async function openConsole(page: Page) {
  await page.goto("/operator");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
}

test("a dismissal is held ten seconds: U undoes it, and after the ten it is sent", async ({ page }) => {
  test.setTimeout(240_000);
  const camera = await cameraId(page, "North wall west");
  await openConsole(page);
  publishDetection(camera, "ROBBERY");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  const row = alerts
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "North wall west" })
    .first();
  await expect(row).toBeVisible({ timeout: 30_000 });
  const incident = await newest(page, camera);

  // Dismiss, then undo inside the window: nothing reaches the server.
  await row.click();
  const decision = page.getByRole("region", { name: "Decision" });
  await decision.getByRole("button", { name: /^Dismiss/ }).click();
  await decision.getByRole("radio", { name: /Camera artefact/ }).click();
  await decision.getByRole("button", { name: "Confirm dismiss" }).click();
  const strip = page.getByRole("status").filter({ hasText: "Dismissing Robbery at North wall west" });
  await expect(strip).toBeVisible();
  await page.locator("body").press("u");
  await expect(strip).toBeHidden();
  expect((await (await page.request.get(`/api/v1/incidents/${incident.incident_id}`)).json()).status).toBe(
    "PENDING_VERIFICATION",
  );

  // Dismiss again and let the window close: sent.
  await alerts
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "North wall west" })
    .first()
    .click();
  await decision.getByRole("button", { name: /^Dismiss/ }).click();
  await decision.getByRole("radio", { name: /Camera artefact/ }).click();
  await decision.getByRole("button", { name: "Confirm dismiss" }).click();
  await expect(strip).toBeVisible();
  await expect(
    page.getByRole("status").filter({ hasText: "Dismissed: Robbery at North wall west." }),
  ).toBeVisible({
    timeout: 30_000,
  });
  await expect
    .poll(
      async () => (await (await page.request.get(`/api/v1/incidents/${incident.incident_id}`)).json()).status,
    )
    .toBe("DISMISSED");

  // And reopened, with a reason, from the day's dismissals.
  await alerts.getByRole("button", { name: "Dismissed in the last day" }).click();
  const dismissed = page.getByRole("listbox", { name: "Dismissed in the last day" });
  await dismissed.getByRole("option").filter({ hasText: "North wall west" }).first().click();
  await decision.getByLabel("Why reopen it?").fill("Played back: a real robbery, dismissed by mistake.");
  await decision.getByRole("button", { name: "Reopen" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: /^Reopened: Robbery at North wall west/ }),
  ).toBeVisible({
    timeout: 30_000,
  });
  expect((await (await page.request.get(`/api/v1/incidents/${incident.incident_id}`)).json()).status).toBe(
    "PENDING_VERIFICATION",
  );
});

test("an alert nobody looks at for a minute sounds and raises a banner", async ({ page }) => {
  test.setTimeout(240_000);
  const camera = await cameraId(page, "Main gate entry");
  await openConsole(page);
  publishDetection(camera, "FIGHTING");
  // The server's sweep runs every 15 s against a 60 s deadline.
  const banner = page
    .getByRole("alert")
    .filter({ hasText: /^Unattended for over a minute: Fighting at Main gate entry/ });
  await expect(banner).toBeVisible({ timeout: 120_000 });
  await banner.getByRole("button", { name: "Open" }).click();
  await expect(
    page
      .getByRole("region", { name: "Decision" })
      .getByRole("heading", { name: "Fighting at Main gate entry" }),
  ).toBeVisible();
});

test("a missed event is reported from the console", async ({ page }) => {
  await openConsole(page);
  await page.getByRole("button", { name: "Report a missed event" }).click();
  const dialog = page.getByRole("dialog", { name: "Report a missed event" });
  await dialog.getByLabel("Camera").selectOption({ label: "Children's park" });
  await dialog.getByLabel("When").selectOption({ label: "2 minutes ago" });
  await dialog.getByRole("radio", { name: "Assault" }).click();
  await dialog.getByRole("button", { name: "Report" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: /^Missed assault at Children's park recorded/ }),
  ).toBeVisible({
    timeout: 30_000,
  });
});

test("coverage says when cameras were not watching", async ({ page }) => {
  await page.goto("/status");
  const coverage = page.getByRole("region", { name: "Coverage" });
  await expect(coverage.getByRole("status")).toHaveText(
    /^(Not watching for .+|Watching throughout this window\.)$/,
    {
      timeout: 30_000,
    },
  );
  await coverage.getByLabel("When").selectOption({ label: "The last 30 days" });
  const camera = coverage.getByLabel("Camera");
  if (await camera.locator("option", { hasText: "Rear service lane" }).count()) {
    // `make demo`'s estate has this camera offline: its gap is still open.
    await camera.selectOption({ label: "Rear service lane" });
    await expect(coverage.getByRole("status")).toContainText("still open now");
    await expect(coverage.getByRole("cell", { name: "Still not watching" }).first()).toBeVisible();
  } else {
    // `make demo-reset`'s estate is all healthy now; Street 4 dropped out on
    // three nights this month, each gap closed.
    await camera.selectOption({ label: "Street 4 junction" });
    await expect(coverage.getByRole("status")).toHaveText(/^Not watching for .+/);
  }
});

test("a camera that drops is raised as an incident within a minute of the cut", async ({ request }) => {
  test.setTimeout(300_000);
  // An administrator's bearer session: cameras are theirs to change.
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
  expect(admin, "an administrator's session").not.toBeNull();
  const name = `Drop test ${Date.now().toString(36)}`;
  const made = await request.post(`${API}/cameras`, {
    headers: admin!,
    data: { name, rtsp_url: "rtsp://rtsp:8554/cam-06", gps_lat: 33.684, gps_lng: 73.048, area: "Test area" },
  });
  expect(made.status(), await made.text()).toBe(201);
  const camera = (await made.json()) as { camera_id: string };
  try {
    // Watched first, then its stream goes away, as a cut cable does.
    await expect
      .poll(
        async () =>
          (
            (await (await request.get(`${API}/cameras`, { headers: admin! })).json()) as {
              camera_id: string;
              status: string;
            }[]
          ).find((c) => c.camera_id === camera.camera_id)?.status,
        { timeout: 90_000 },
      )
      .toBe("HEALTHY");
    const cut = Date.now();
    await request.patch(`${API}/cameras/${camera.camera_id}`, {
      headers: admin!,
      data: { rtsp_url: "rtsp://rtsp:8554/no-longer-there" },
    });
    // Measured at the server: the incident is MEDIUM, and on a development
    // estate with a backlog of HIGHs it sorts below the queue's first fifty.
    await expect
      .poll(
        async () => {
          const r = await request.get(`${API}/incidents`, {
            headers: admin!,
            params: { camera_id: camera.camera_id, page_size: "5" },
          });
          return ((await r.json()) as { items: { crime_class: string }[] }).items.some(
            (i) => i.crime_class === "CAMERA_OFFLINE",
          );
        },
        { timeout: 90_000 },
      )
      .toBe(true);
    const tookMs = Date.now() - cut;
    console.log(`camera dropped to its incident: ${tookMs} ms`);
    // NFR-REL-1's 30 s to notice, plus the pipeline's restart on the new address.
    expect(tookMs).toBeLessThan(60_000);
  } finally {
    await request.delete(`${API}/cameras/${camera.camera_id}`, { headers: admin! });
  }
});
