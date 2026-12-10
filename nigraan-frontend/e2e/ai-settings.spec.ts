import { expectAccessible } from "./a11y";
import { expect, needsStack, test } from "./fixtures";

/**
 * AI settings (F2, scene 6; FR-M13-05): a change is saved, and the page then
 * says the running pipeline applied it, which the pipeline itself records
 * after re-reading the row. Settings no component uses yet say so. The value
 * is put back at the end.
 *
 * Needs `make demo` with its pipeline; skips where there is no API.
 */

needsStack();
test.use({ account: "admin" });

test("a setting changed on the page is applied by the running pipeline, and the page says so", async ({
  page,
}) => {
  test.setTimeout(90_000);
  await page.goto("/admin/ai");
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "AI settings" })).toBeVisible();
  // The applied line, by its words: while the socket connects, a "live updates
  // paused" line is a second status on the page.
  const status = main.getByRole("status").filter({ hasText: /pipeline/ });
  await expect(status).toContainText("The running pipeline applied these settings at");
  await expectAccessible(page, [], ["main"]);

  // Which settings act now, and which wait for their component.
  await expect(main.getByText("Least movement noticed").locator("..")).toContainText("Acts now");
  // The screener score acts now too, since the learned path (phase 5) applies it.
  await expect(main.getByText("Same-person likeness").locator("..")).toContainText("Stored for later");

  const field = main.getByLabel(/Chaotic movement/);
  const original = await field.inputValue();
  const changed = String(Math.round((Number(original) + 0.5) * 10) / 10);
  try {
    const appliedBefore = await status.textContent();
    await field.fill(changed);
    await expect(main.getByText("Unsaved changes")).toBeVisible();
    await main.getByRole("button", { name: "Save settings" }).click();
    // A new "applied at": the pipeline applied this change, not the last one.
    await expect
      .poll(
        async () => {
          const text = (await status.textContent()) ?? "";
          return text.includes("applied these settings at") && text !== appliedBefore;
        },
        { timeout: 15_000 },
      )
      .toBe(true);
    await expect(main.getByLabel(/Chaotic movement/)).toHaveValue(changed);
  } finally {
    await page.reload();
    await main.getByLabel(/Chaotic movement/).fill(original);
    const save = main.getByRole("button", { name: "Save settings" });
    if (await save.isEnabled()) await save.click();
    await expect(main.getByLabel(/Chaotic movement/)).toHaveValue(original);
  }
});
