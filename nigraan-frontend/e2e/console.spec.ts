import { expectAccessible } from "./a11y";
import { expect, needsStack, publishDetection, test } from "./fixtures";

/**
 * The operator console (F3; FR-M07-01 to -07).
 *
 * A detection published to the stream, as the pipeline publishes one, becomes
 * a row in the queue within a second of the socket's broadcast (FR-M07-02),
 * measured from the frame to the row; a HIGH raises its banner, a CRITICAL its
 * blocking dialog. The decision is made once by mouse and once by keyboard
 * alone (FR-M07-07), each two steps (equal cost, FR-M07-05).
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();
test.use({ account: "operator" });

async function cameraId(page: import("@playwright/test").Page, name: string): Promise<string> {
  const cameras = (await (await page.request.get("/api/v1/cameras")).json()) as {
    camera_id: string;
    name: string;
  }[];
  return cameras.find((c) => c.name === name)!.camera_id;
}

/** When the socket delivered `incident:created` for this camera, by the test's clock. */
function watchArrival(page: import("@playwright/test").Page, camera: string): { at: number | null } {
  const seen = { at: null as number | null };
  page.on("websocket", (ws) =>
    ws.on("framereceived", (frame) => {
      const text = typeof frame.payload === "string" ? frame.payload : "";
      if (seen.at === null && text.includes('"incident:created"') && text.includes(camera))
        seen.at = Date.now();
    }),
  );
  return seen;
}

test("a HIGH arrives within a second of the broadcast, and is verified by mouse in two steps", async ({
  page,
}) => {
  test.setTimeout(240_000);
  const camera = await cameraId(page, "Main gate exit");
  const arrival = watchArrival(page, camera);
  // The row's moment, taken in the page as it is added: a visibility check
  // polls at widening intervals and would add up to a second of its own.
  await page.addInitScript(() => {
    new MutationObserver(() => {
      const w = window as unknown as { __robberyRowAt?: number };
      if (w.__robberyRowAt) return;
      const rows = document.querySelectorAll('[role="option"]');
      for (const row of Array.from(rows)) {
        if (row.textContent?.includes("Robbery") && row.textContent.includes("Main gate exit")) {
          w.__robberyRowAt = Date.now();
          return;
        }
      }
    }).observe(document, { childList: true, subtree: true, characterData: true });
  });
  await page.goto("/operator");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  await expect(alerts.getByRole("heading", { name: /Needs a decision/ })).toBeVisible();
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
  await page.getByRole("button", { name: /Turn sound on/ }).click();
  await expectAccessible(page, [], ["main"]);

  publishDetection(camera, "ROBBERY");
  const row = alerts
    .getByRole("option")
    .filter({ hasText: "Robbery" })
    .filter({ hasText: "Main gate exit" })
    .first();
  await expect(row).toBeVisible({ timeout: 15_000 });
  const shown = (await page.evaluate(
    () => (window as unknown as { __robberyRowAt?: number }).__robberyRowAt,
  ))!;
  expect(arrival.at, "the socket announced it").not.toBeNull();
  expect(shown - arrival.at!, "row on screen after the broadcast, ms").toBeLessThan(1000);
  await expect(
    // A HIGH is announced assertively: an alert, not a status.
    page.getByRole("alert", { name: "High alert: Robbery at Main gate exit" }),
  ).toBeVisible();

  await row.click();
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision.getByRole("heading", { name: "Robbery at Main gate exit" })).toBeVisible();
  await expectAccessible(page, [], ["main"]);
  await decision.getByRole("button", { name: /^Verify/ }).click();
  await expect(decision.getByText(/Verify this as a real robbery at Main gate exit\?/)).toBeVisible();
  await decision.getByRole("button", { name: /Confirm verify/ }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Verified: Robbery at Main gate exit." }),
  ).toBeVisible();

  // Now in progress; dispatching needs a guard on duty, and the panel says if there is none.
  // The panel stays on it: dispatch is the next move after a verify.
  await expect(decision.getByText(/Dispatch a guard|No guard is on duty/).first()).toBeVisible();
  await decision.getByRole("button", { name: "Stand down" }).click();
  await decision.getByRole("radio", { name: /Something else/ }).click();
  await decision.getByRole("button", { name: /Confirm stand down/ }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Recalled: Robbery at Main gate exit." }),
  ).toBeVisible();
});

test("dismissing by keyboard alone: J to select, D, a reason by number, Enter", async ({ page }) => {
  test.setTimeout(240_000);
  // In both estates, `make demo`'s and `make demo-reset`'s.
  const camera = await cameraId(page, "Children's park");
  await page.goto("/operator");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
  publishDetection(camera, "ROBBERY");
  const alerts = page.getByRole("complementary", { name: "Alerts" });
  await expect(alerts.getByRole("option").filter({ hasText: "Children's park" }).first()).toBeVisible({
    timeout: 15_000,
  });
  // Out of any field, so the console hears the keys.
  await page.locator("body").press("Escape");
  await page.keyboard.press("j");
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision.getByRole("heading", { name: "Robbery at Children's park" })).toBeVisible();
  await page.keyboard.press("d");
  await page.keyboard.press("2");
  await expect(decision.getByRole("radio", { name: /Camera artefact/ })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("status").filter({ hasText: "Dismissed: Robbery at Children's park." }),
  ).toBeVisible();
});

test("a CRITICAL opens the blocking dialog, verified already, and acknowledging opens it", async ({
  page,
}) => {
  test.setTimeout(240_000);
  const camera = await cameraId(page, "North wall east");
  await page.goto("/operator");
  await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
    timeout: 30_000,
  });
  publishDetection(camera, "UNCLASSIFIED", "PANIC", 1.0);
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("at North wall east", { timeout: 15_000 });
  await expectAccessible(page, [], ['[role="alertdialog"]']);
  await dialog.getByRole("button", { name: /Acknowledge/ }).click();
  await expect(page.getByRole("region", { name: "Decision" }).getByText(/Arrived verified/)).toBeVisible();
});

test("alert sounds switch off and on from the console, and stay as chosen", async ({ page }) => {
  await page.goto("/operator");
  const toggle = page.getByRole("button", { name: /^Sound (on|off)$/ });
  if ((await toggle.getAttribute("aria-pressed")) === "false") await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await toggle.click();
  await expect(page.getByRole("button", { name: "Sound off" })).toHaveAttribute("aria-pressed", "false");
  // Nothing to arm while sound is off.
  await expect(page.getByRole("button", { name: /Turn sound on/ })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Sound off" })).toBeVisible();
  await page.getByRole("button", { name: "Sound off" }).click();
  await expect(page.getByRole("button", { name: "Sound on" })).toHaveAttribute("aria-pressed", "true");
});
