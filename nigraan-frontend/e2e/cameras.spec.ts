import { expectAccessible } from "./a11y";
import { SIGN_IN_TIMEOUT, expect, needsStack, redis, sql, test } from "./fixtures";

/**
 * Cameras (F2, scene 4; B3): the administrator adds a camera with Test
 * Connection and the running pipeline starts watching it, its first frame on
 * the screen within a minute and no restart; then edits it, takes it out of
 * service and returns it. The RTSP simulator's streams stand in for cameras,
 * addressed as the server sees them (`rtsp:8554`).
 *
 * The camera is deleted through the database at the end: the API keeps every
 * camera, and a run should leave the estate as it found it.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();
test.use({ account: "admin" });

test("a camera added with Test Connection goes live without a restart, and is edited, retired and returned", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const name = `Gate test ${Date.now()}`;
  await page.goto("/admin/cameras");
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "Cameras" })).toBeVisible();
  await expectAccessible(page, [], ["main"]);

  try {
    await main.getByRole("button", { name: "Add camera" }).click();
    const dialog = page.getByRole("dialog", { name: "Add a camera" });
    await dialog.getByLabel("Name", { exact: true }).fill(name);
    await dialog.getByLabel("Area", { exact: true }).fill("Test gate");
    await dialog.getByLabel("Stream address", { exact: true }).fill("rtsp://rtsp:8554/nothing-here");
    await dialog.getByLabel("Latitude").fill("33.6847");
    await dialog.getByLabel("Longitude").fill("73.0483");

    // A wrong path is refused in words; the right one shows the frame.
    await dialog.getByRole("button", { name: "Test connection" }).click();
    await expect(dialog.getByRole("status")).toContainText("Could not connect", { timeout: SIGN_IN_TIMEOUT });
    await dialog.getByLabel("Stream address", { exact: true }).fill("rtsp://rtsp:8554/cam-06");
    await dialog.getByRole("button", { name: "Test connection" }).click();
    await expect(dialog.getByRole("img", { name: "The frame the camera sent" })).toBeVisible({
      timeout: SIGN_IN_TIMEOUT,
    });
    await expect(dialog.getByRole("status")).toContainText("Connected");
    await expectAccessible(page, [], ['[role="dialog"]']);
    await dialog.getByRole("button", { name: "Add camera" }).click();
    await expect(main.getByRole("status")).toContainText(`${name} is added`);

    // The pipeline starts watching it: its own frame replaces "No picture".
    const row = main.getByRole("row", { name: new RegExp(name) });
    await expect(row.getByRole("img", { name: `What ${name} sees now` })).toBeVisible({ timeout: 90_000 });
    await expect(row).toContainText("Healthy");

    // Edited: the saved address stays hidden, and only the name changes.
    await row.getByRole("button", { name: `Manage ${name}` }).click();
    await page.getByRole("menuitem", { name: "Edit details" }).click();
    const edit = page.getByRole("dialog", { name: `Edit ${name}` });
    await expect(edit.getByLabel("Stream address", { exact: true })).toHaveValue("");
    await edit.getByLabel("Name", { exact: true }).fill(`${name} renamed`);
    await edit.getByRole("button", { name: "Save" }).click();
    const renamed = main.getByRole("row", { name: new RegExp(`${name} renamed`) });
    await expect(renamed).toBeVisible();

    // Out of service, kept, and back.
    await renamed.getByRole("button", { name: `Manage ${name} renamed` }).click();
    await page.getByRole("menuitem", { name: "Take out of service" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Take out of service" }).click();
    await expect(main.getByRole("row", { name: new RegExp(`${name} renamed`) })).toHaveCount(0);
    await main.getByLabel("Show").selectOption("retired");
    const retired = main.getByRole("row", { name: new RegExp(`${name} renamed`) });
    await expect(retired).toContainText("Out of service");
    await retired.getByRole("button", { name: `Manage ${name} renamed` }).click();
    await page.getByRole("menuitem", { name: "Return to service" }).click();
    await expect(main.getByRole("status")).toContainText("back in service");
  } finally {
    // Out of service first: an incident raised on it while it was live keeps
    // the row, and a refused delete left a seventh camera on the wall.
    sql(`UPDATE cameras SET is_active = false WHERE name LIKE '${name}%';`);
    try {
      sql(`DELETE FROM cameras WHERE name LIKE '${name}%';`);
    } catch {
      // Kept, out of service, for the incidents that name it.
    }
    // As the API does after any camera change, so the pipeline lets it go.
    redis("PUBLISH", "config:pipeline", "cameras");
  }
});
