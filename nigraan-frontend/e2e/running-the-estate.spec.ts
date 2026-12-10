import { expectAccessible } from "./a11y";
import { expect, needsStack, test } from "./fixtures";

/**
 * Running the estate (F2, scene 7): the plain-language status page any role
 * opens (FR-M13-09), the administrator's services and backups (FR-M13-07/08),
 * and the audit log with its filters and CSV (FR-M13-06).
 *
 * Needs `make demo`; skips where there is no API (CI has none).
 */

needsStack();

test.describe("as an operator", () => {
  test.use({ account: "operator" });

  test("the status page says in plain words whether the system is working", async ({ page }) => {
    await page.goto("/status");
    const main = page.getByRole("main");
    await expect(main.getByRole("heading", { name: "System status" })).toBeVisible();
    await expect(main.getByText(/\d+ of \d+ cameras are being watched/)).toBeVisible();
    await expect(main.getByText(/Running\. Last heard from at/)).toBeVisible();
    await expect(main.getByText(/of the disk is used/)).toBeVisible();
    await expectAccessible(page, [], ["main"]);
    // The administrator's pages stay closed.
    await page.goto("/admin/system");
    await expect(page).not.toHaveURL(/\/admin/);
  });
});

test.describe("as the administrator", () => {
  test.use({ account: "admin" });

  test("services, backups and the audit log, with a CSV that is itself recorded", async ({ page }) => {
    test.setTimeout(90_000);
    await page.goto("/admin/system");
    const main = page.getByRole("main");
    const services = main.getByRole("region", { name: "Services" });
    for (const name of ["Database", "Message broker", "Detection pipeline", "Evidence storage"]) {
      await expect(services.getByRole("listitem").filter({ hasText: name })).toContainText("Working");
    }
    await expect(main.getByRole("region", { name: "Backups" })).toContainText("Evidence clips");
    await expectAccessible(page, [], ["main"]);

    await main
      .getByRole("navigation", { name: "Administration" })
      .getByRole("link", { name: "Audit log" })
      .click();
    await expect(main.getByRole("heading", { name: "Audit log" })).toBeVisible();
    await main.getByLabel("Action").selectOption("LOGIN");
    const rows = main.getByRole("row");
    // The log says what happened in words; the filter still takes the code.
    await expect(rows.nth(1)).toContainText("Signed in");
    await expectAccessible(page, [], ["main"]);

    // Today's, by the administrator: enough to prove the file, small enough on a loaded machine.
    const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
    await main.getByLabel("From").fill(today);
    // By name: her badge number differs between `make demo` and `make demo-reset`,
    // and waiting for one estate's label stalled the test in the other.
    const sana = main.getByLabel("Person").locator("option", { hasText: "Sana Malik" });
    await main.getByLabel("Person").selectOption((await sana.getAttribute("value"))!);
    await expect(rows.nth(1)).toContainText("Sana Malik");
    const downloaded = page.waitForEvent("download");
    await main.getByRole("button", { name: "Download CSV" }).click();
    const file = await downloaded;
    expect(file.suggestedFilename()).toBe("nigraan-audit-log.csv");

    await main.getByLabel("Action").selectOption("AUDIT_LOG_EXPORTED");
    await expect(rows.nth(1)).toContainText("Audit log downloaded");
    await expect(rows.nth(1)).toContainText("Sana Malik");
  });
});
