import { randomUUID } from "node:crypto";

import { expect, test } from "@playwright/test";

/**
 * The realtime service end to end (FR-M06-07): a guard presses panic on the
 * API, and the operator's open console receives `incident:created` on its
 * cookie-authenticated socket and refetches its queue. One real panic incident
 * is created per run, as the backend's live tests create theirs.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

const API = process.env.NIGRAAN_API ?? "http://localhost:8000/api/v1";
const PASSWORD = "nigraan-dev-1234";

let stackUp = false;
test.beforeAll(async ({ request }) => {
  stackUp = await request
    .get(API.replace("/api/v1", "/health"), { timeout: 3000 })
    .then((r) => r.ok())
    .catch(() => false);
});

test("a guard's panic reaches the operator's console live", async ({ page, request }) => {
  test.skip(!stackUp, `no API at ${API}; run make demo`);

  const received: { at: number; text: string }[] = [];
  page.on("websocket", (ws) => {
    if (!ws.url().includes("/socket.io/")) return;
    ws.on("framereceived", (f) => received.push({ at: Date.now(), text: String(f.payload) }));
  });

  await page.goto("/login");
  await page.getByLabel("Email").fill("operator@nigraan.example");
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/operator$/);
  // The socket's welcome packet: connected and authenticated on the cookie.
  await expect.poll(() => received.some((f) => f.text.startsWith("40{"))).toBe(true);

  const login = await request.post(`${API}/auth/login`, {
    data: { email: "guard@nigraan.example", password: PASSWORD },
  });
  const { access_token } = await login.json();
  const refetched = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/v1/incidents");
  const pressed = Date.now();
  const panic = await request.post(`${API}/guards/me/panic`, {
    headers: { Authorization: `Bearer ${access_token}` },
    data: { lat: 33.6844, lng: 73.0479, client_action_id: randomUUID() },
  });
  expect(panic.status()).toBe(201);
  const { incident_id } = await panic.json();

  await expect
    .poll(
      () =>
        received.some(
          (f) => f.at >= pressed && f.text.includes(`"incident:created"`) && f.text.includes(incident_id),
        ),
      {
        timeout: 15_000,
      },
    )
    .toBe(true);
  expect((await refetched).ok(), "the service refetched the queue").toBe(true);
});
