import { expectAccessible } from "./a11y";
import { expect, logsSince, needsStack, redis, sql, test } from "./fixtures";

/**
 * Zones (F2, scene 5; FR-M07-09): the administrator draws a zone over a
 * camera's current frame, arms it, gives it a priority, and the running
 * pipeline reloads its zones within seconds (its own log says so); then edits
 * and removes it. The zone editor's first session in a real browser (D38).
 *
 * The zone is deleted through the database at the end: the API keeps removed
 * zones for the incidents that name them.
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();
test.use({ account: "admin" });

test("a zone drawn over a camera's frame reaches the running pipeline, and is edited and removed", async ({
  page,
}) => {
  test.setTimeout(150_000);
  const name = `Test lane ${Date.now()}`;
  await page.goto("/admin/zones");
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "Zones" })).toBeVisible();

  try {
    await main
      .getByRole("navigation", { name: "Cameras" })
      .getByRole("button", { name: /Main gate exit/ })
      .click();
    const section = main.getByRole("region", { name: "Main gate exit's zones" });
    await expect(section.getByRole("img", { name: "Main gate exit's frame with its zones" })).toBeVisible();
    await section.getByRole("button", { name: "New zone" }).click();

    // Four clicks over the frame make a closed shape.
    const canvas = section.getByRole("application");
    // Into view first: the screen scrolls inside the shell, and a click below
    // the window's edge lands nowhere (the lower two points went missing).
    await canvas.scrollIntoViewIfNeeded();
    // Measured again for every click, relative to the area itself: the frame
    // can finish loading between clicks and move or resize the area under them.
    let box = (await canvas.boundingBox())!;
    for (const [x, y] of [
      [0.2, 0.3],
      [0.8, 0.3],
      [0.8, 0.8],
      [0.2, 0.8],
    ]) {
      box = (await canvas.boundingBox())!;
      await canvas.click({ position: { x: x * box.width, y: y * box.height } });
    }
    await expect(canvas).toHaveAccessibleName(/4 points/);

    await section.getByLabel("Name", { exact: true }).fill(name);
    await section.getByLabel("Priority", { exact: true }).selectOption("HIGH");
    await section.getByLabel(/Guard zone/).check();
    await expectAccessible(page, [], ["main"]);

    const saved = new Date(Date.now() - 1000);
    await section.getByRole("button", { name: "Save zone" }).click();
    await expect(main.getByRole("status")).toContainText(`${name} is saved`);
    const row = section.getByRole("listitem").filter({ hasText: name });
    await expect(row).toContainText("Every day, 22:00 to 06:00");
    await expect(row).toContainText("Guard zone");
    await expect(row).toContainText("High");

    // It lands where it was drawn: the stored polygon is the clicks, normalised (D38).
    const stored = (await (await page.request.get("/api/v1/zones")).json()) as {
      name: string;
      polygon: number[][];
    }[];
    const polygon = stored.find((z) => z.name === name)!.polygon;
    const clicked = [
      [0.2, 0.3],
      [0.8, 0.3],
      [0.8, 0.8],
      [0.2, 0.8],
    ];
    polygon.forEach(([x, y], i) => {
      expect(Math.abs(x - clicked[i][0])).toBeLessThan(0.01);
      expect(Math.abs(y - clicked[i][1])).toBeLessThan(0.01);
    });

    // The pipeline reloaded its zones on the change, without a restart.
    await expect
      .poll(() => /zones reloaded/.test(logsSince("pipeline", saved)), { timeout: 20_000 })
      .toBe(true);

    // Edited: the shape and hours come back as saved.
    await row.getByRole("button", { name: "Edit" }).click();
    await expect(section.getByRole("application")).toHaveAccessibleName(/4 points/);
    await section.getByLabel("Name", { exact: true }).fill(`${name} renamed`);
    await section.getByRole("button", { name: "Save zone" }).click();
    const renamed = section.getByRole("listitem").filter({ hasText: `${name} renamed` });
    await expect(renamed).toBeVisible();

    await renamed.getByRole("button", { name: "Remove" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Remove zone" }).click();
    await expect(main.getByRole("status")).toContainText("is removed");
    await expect(section.getByRole("listitem").filter({ hasText: name })).toHaveCount(0);
  } finally {
    sql(`DELETE FROM zones WHERE name LIKE '${name}%';`);
    redis("PUBLISH", "config:pipeline", "zones");
  }
});
