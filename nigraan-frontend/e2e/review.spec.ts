import { writeFileSync } from "node:fs";

import { expect, needsStack, test } from "./fixtures";

/**
 * F6, the review (M09, M10): the shift briefing, the heatmap with its class
 * filter, trends with their peaks, patrol planning, the printed summary, the
 * AI's record stated honestly, and the heatmap on the command map.
 *
 * Run as security command, which sees the same review as the society manager:
 * the revocation journey owns the manager account (decided in F6). Needs
 * `make demo`.
 */

needsStack();
test.use({ account: "command" });

test("the estate over weeks: headline figures, briefing, heatmap, trends, patrol, and the summary on paper", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await page.goto("/analytics");
  await expect(page.getByRole("heading", { level: 1, name: "Analytics" })).toBeVisible();
  const figures = page.getByRole("region", { name: "Headline figures" });
  await expect(figures.getByText("Incidents raised")).toBeVisible({ timeout: 30_000 });
  await expect(figures.getByText("Median response")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Response times" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Start of shift" })).toBeVisible();
  await expect(page.locator("blockquote").first()).toBeVisible({ timeout: 30_000 });
  // Only the screen scrolls, never the page: a hidden label once made the
  // document taller than the window and the sidebar scrolled away with it.
  const overflow = await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight);
  expect(overflow).toBeLessThanOrEqual(0);
  await expect(page.getByRole("figure").filter({ hasText: "llama" })).toHaveCount(0);

  const map = page.getByRole("region", { name: "Heatmap" });
  await expect(map.locator("path.nigraan-heat").first()).toBeVisible({ timeout: 30_000 });
  const everything = await page.getByText(/verified incidents; larger circles/).textContent();
  await page.getByLabel("Class").selectOption({ label: "Robbery" });
  await expect(page.getByText(/verified incidents; larger circles/)).not.toHaveText(everything!);

  await expect(
    page.getByText(/^Verified incidents\. Busiest hour \d\d:00 to \d\d:00; busiest day \w{3}\.$/),
  ).toBeVisible();
  await expect(page.getByRole("list", { name: "By hour of day" }).getByRole("listitem")).toHaveCount(24);
  await expect(page.getByRole("heading", { name: "Busiest places" })).toBeVisible();
  await expect(page.getByText("Counts and how recently, with no risk score.")).toBeVisible();

  await page.getByLabel("Over").selectOption({ label: "The last 90 days" });
  const ninety = (await (await page.request.get("/api/v1/analytics/trends?days=90")).json()) as {
    total: number;
  };
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("heading", { name: "Estate summary" })).toBeVisible();
  await expect(page.getByText("The last 90 days, printed")).toBeVisible();
  // The 90 days' own numbers, not the previous window's while the new one loads.
  await expect(page.getByText(`${ninety.total} verified incidents.`, { exact: false })).toBeVisible({
    timeout: 30_000,
  });
  const pdf = await page.pdf({ format: "A4", printBackground: true });
  writeFileSync("test-results/estate-summary.pdf", pdf);
  await page.emulateMedia({ media: "screen" });
});

test("the AI: what cannot be shown yet and why, and what the estate records", async ({ page }) => {
  await page.goto("/analytics");
  await page.getByRole("tab", { name: "The AI" }).click();
  await expect(page.getByText(/^No evaluation run is recorded yet\./)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/within a ±5-second tolerance, matched one-to-one/)).toBeVisible();
  await expect(page.getByRole("list", { name: "Each stage" }).getByRole("listitem").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "False alarms in shadow mode" })).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Dismissal rate by day" }).getByRole("listitem").first(),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Missed events reported" })).toBeVisible();
  await page.screenshot({ path: "test-results/review-ai.png", fullPage: true });
});

test("the heatmap over the command map, on request", async ({ page }) => {
  await page.goto("/command");
  const map = page.getByRole("region", { name: "Estate map" });
  await expect(map.locator("path.nigraan-heat")).toHaveCount(0);
  await page.getByRole("button", { name: "Heatmap, 30 days" }).click();
  await expect(map.locator("path.nigraan-heat").first()).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Heatmap, 30 days" }).click();
  await expect(map.locator("path.nigraan-heat")).toHaveCount(0);
});
