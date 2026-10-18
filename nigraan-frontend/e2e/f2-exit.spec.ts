import { spawnSync } from "node:child_process";

import { expectAccessible } from "./a11y";
import { SIGN_IN_TIMEOUT, expect, test, totpCode } from "./fixtures";

/**
 * F2's exit journey: the estate set up from nothing (FRONTEND_PLAN §6, F2).
 *
 * Starts from an empty estate (`python -m app.seed --empty`, B16): one
 * administrator, no authenticator, no cameras, no zones, no other accounts.
 * The administrator signs in and sets the authenticator up, creates the
 * operator's and command's accounts, adds a camera that the pipeline starts
 * watching (it turns healthy), draws a zone the pipeline loads, and reads the
 * status page. `DEMO_SCRIPT.md` §1.5 is written from this run.
 *
 * **Runs only against a stack that starts empty**, which the development
 * stack does not (it holds the full seed and whatever has been made on it).
 * `EXIT_BASE` names a console whose API holds an empty estate, and
 * `EXIT_PIPELINE` the container of that estate's pipeline, whose log shows
 * the zone being loaded; without them the journey skips. FRONTEND_PLAN §12
 * says how to stand one up beside the development stack.
 */

const BASE = process.env.EXIT_BASE;
const PIPELINE = process.env.EXIT_PIPELINE;

test.skip(!BASE || !PIPELINE, "set EXIT_BASE and EXIT_PIPELINE to a stack that starts empty");
test.use({ baseURL: BASE, storageState: { cookies: [], origins: [] } });

/** The empty estate's pipeline log since a moment; Docker splits it across stdout and stderr. */
function pipelineLogSince(since: Date): string {
  const run = spawnSync("docker", ["logs", PIPELINE!, "--since", since.toISOString()], { encoding: "utf8" });
  return `${run.stdout}${run.stderr}`;
}

test("an empty estate is set up end to end: authenticator, accounts, a camera, a zone, the status page", async ({
  page,
}) => {
  test.setTimeout(420_000);
  const main = page.getByRole("main");

  // ── The first sign-in sets the authenticator up ─────────────────────────────
  await page.goto("/login");
  await page.getByLabel("Email").fill("admin@nigraan.example");
  await page.getByLabel("Password", { exact: true }).fill("nigraan-dev-1234");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/sign-in\/authenticator$/, { timeout: SIGN_IN_TIMEOUT });
  const key = ((await page.getByLabel("Authenticator key").textContent()) ?? "").replaceAll(" ", "");
  await page.getByLabel("Six-digit code").fill(totpCode(key));
  await page.getByRole("button", { name: "Turn on the authenticator" }).click();
  await expect(page.getByRole("list", { name: "Recovery codes" }).getByRole("listitem")).toHaveCount(10);
  await page.getByLabel("I have saved these codes").check();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/admin$/, { timeout: SIGN_IN_TIMEOUT });

  // ── The overview says what is missing ───────────────────────────────────────
  await expect(
    main.getByText(/No active operator, security command, field guard, society \w+ account yet/),
  ).toBeVisible();
  await expect(main.getByText("No cameras yet.")).toBeVisible();
  await expectAccessible(page, [], ["main"]);

  // ── The accounts ────────────────────────────────────────────────────────────
  await main.getByRole("link", { name: "Manage accounts" }).click();
  for (const [name, email, role] of [
    ["Ayesha Khan", "operator@nigraan.example", "OPERATOR"],
    ["Bilal Ahmed", "command@nigraan.example", "SECURITY_COMMAND"],
  ]) {
    await main.getByRole("button", { name: "New account" }).click();
    const dialog = page.getByRole("dialog", { name: "New account" });
    await dialog.getByLabel("Full name").fill(name);
    await dialog.getByLabel("Email").fill(email);
    await dialog.getByLabel("Role").selectOption(role);
    await dialog.getByRole("button", { name: "Create account" }).click();
    const created = page.getByRole("dialog", { name: "Account created" });
    await expect(created).toContainText(/NG-\d{4}/);
    await created.getByRole("button", { name: "Done" }).click();
    await expect(main.getByRole("row", { name: new RegExp(name) })).toContainText("Password change pending");
  }

  // ── A camera, watched within a minute ───────────────────────────────────────
  await main
    .getByRole("navigation", { name: "Administration" })
    .getByRole("link", { name: "Cameras" })
    .click();
  await main.getByRole("button", { name: "Add camera" }).click();
  const dialog = page.getByRole("dialog", { name: "Add a camera" });
  await dialog.getByLabel("Name", { exact: true }).fill("Main gate entry");
  await dialog.getByLabel("Area", { exact: true }).fill("Main gate");
  await dialog.getByLabel("Stream address", { exact: true }).fill("rtsp://rtsp:8554/cam-01");
  await dialog.getByLabel("Latitude").fill("33.6844");
  await dialog.getByLabel("Longitude").fill("73.0479");
  await dialog.getByRole("button", { name: "Test connection" }).click();
  await expect(dialog.getByRole("img", { name: "The frame the camera sent" })).toBeVisible({
    timeout: SIGN_IN_TIMEOUT,
  });
  await dialog.getByRole("button", { name: "Add camera" }).click();
  const row = main.getByRole("row", { name: /Main gate entry/ });
  await expect(row.getByRole("img", { name: "What Main gate entry sees now" })).toBeVisible({
    timeout: 120_000,
  });
  await expect(row).toContainText("Healthy", { timeout: 60_000 });

  // ── A zone, loaded by the pipeline ──────────────────────────────────────────
  await main.getByRole("navigation", { name: "Administration" }).getByRole("link", { name: "Zones" }).click();
  const section = main.getByRole("region", { name: "Main gate entry's zones" });
  await expect(section.getByRole("img", { name: "Main gate entry's frame with its zones" })).toBeVisible();
  await section.getByRole("button", { name: "New zone" }).click();
  const canvas = section.getByRole("application");
  const box = (await canvas.boundingBox())!;
  for (const [x, y] of [
    [0.25, 0.4],
    [0.75, 0.4],
    [0.75, 0.9],
    [0.25, 0.9],
  ]) {
    await page.mouse.click(box.x + x * box.width, box.y + y * box.height);
  }
  await section.getByLabel("Name", { exact: true }).fill("Main gate approach");
  await section.getByLabel("Priority", { exact: true }).selectOption("HIGH");
  const saved = new Date(Date.now() - 1000);
  await section.getByRole("button", { name: "Save zone" }).click();
  await expect(section.getByRole("listitem").filter({ hasText: "Main gate approach" })).toBeVisible();
  await expect.poll(() => /zones reloaded/.test(pipelineLogSince(saved)), { timeout: 30_000 }).toBe(true);

  // ── The status page ─────────────────────────────────────────────────────────
  await page.getByRole("link", { name: "Status" }).click();
  await expect(main.getByText("1 of 1 cameras are being watched.")).toBeVisible({ timeout: 30_000 });
  await expect(main.getByText(/Running\. Last heard from at/)).toBeVisible();
});
