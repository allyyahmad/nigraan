import { writeFileSync } from "node:fs";

import { expectAccessible } from "./a11y";
import { expect, needsStack, sql, test } from "./fixtures";

/**
 * F5, investigating and reporting (FR-M08-05, -06, -08, FR-M05-05, M12):
 * search that finds an incident beyond the first hundred, the record's tabs,
 * an unmask behind a reason that reaches the audit log, the account in words,
 * the report on A4, and the assistant's answers as tables, in Urdu for a
 * reader whose language is Urdu.
 *
 * As security command, who may unmask and print. Needs `make demo`.
 */

needsStack();
test.use({ account: "command" });

type Page = import("@playwright/test").Page;

async function incidentWithOriginal(page: Page): Promise<string | null> {
  const list = (await (await page.request.get("/api/v1/incidents?page_size=60")).json()) as {
    items: { incident_id: string }[];
  };
  for (const i of list.items) {
    const r = await page.request.get(`/api/v1/incidents/${i.incident_id}/evidence`);
    if (r.ok() && (await r.json()).original_available) return i.incident_id;
  }
  return null;
}

test("search finds an incident beyond the first hundred, and opens its record", async ({ page }) => {
  test.setTimeout(180_000);
  const deep = (await (await page.request.get("/api/v1/incidents?page_size=1&page=150")).json()) as {
    items: { incident_id: string }[];
  };
  test.skip(deep.items.length === 0, "fewer than 150 incidents");
  const wanted = deep.items[0].incident_id;

  await page.goto("/command");
  const search = page.getByRole("combobox", { name: "Search every incident" });
  await search.fill(wanted.slice(0, 8));
  const result = page.getByRole("listbox", { name: "Matching incidents" }).getByRole("option").first();
  await expect(result).toContainText(wanted.slice(0, 8), { timeout: 30_000 });
  await result.click();
  await expect(page).toHaveURL(new RegExp(`/incidents/${wanted}$`));
  await expect(page.getByRole("tablist", { name: "The incident's record" })).toBeVisible();

  // The record's tabs.
  await page.getByRole("tab", { name: "Response log" }).click();
  await expect(page.getByRole("list", { name: "Every step" }).getByRole("listitem").first()).toBeVisible();
  await page.getByRole("tab", { name: "Suspect trail" }).click();
  await expect(page.getByText(/Nobody was recorded around this incident|Choose who to follow/)).toBeVisible();
});

test("an unmask needs a reason and lands in the audit log; the report prints on A4", async ({ page }) => {
  test.setTimeout(240_000);
  const id = await incidentWithOriginal(page);
  test.skip(id === null, "no incident with an unblurred original yet");
  await page.goto(`/incidents/${id}`);

  const show = page.getByRole("button", { name: "Show the original" });
  await expect(show).toBeDisabled();
  const reason = `Reviewing the approach, run ${Date.now().toString(36)}`;
  await page.getByLabel("Reason").fill(reason);
  await show.click();
  await expect(page.getByRole("heading", { name: "The unblurred original" })).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByText(`“${reason}”`)).toBeVisible();
  expect(
    sql(
      `SELECT count(*) FROM audit_logs WHERE action = 'UNMASK_REQUESTED' AND details->>'reason' = '${reason}'`,
    ),
  ).toBe("1");

  // The account in words, counted against the hour.
  await page.getByRole("tab", { name: "Narration" }).click();
  await page.getByRole("button", { name: "Write the account" }).click();
  await expect(page.locator("blockquote")).toContainText(id!.slice(0, 8), { timeout: 30_000 });
  await expect(page.getByText(/questions left this hour/)).toBeVisible();

  // The report: on paper, it alone; and an A4 PDF from it.
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("heading", { name: "Incident report" })).toBeVisible();
  await expect(page.getByRole("banner", { name: "System status" })).toBeHidden();
  await expect(page.getByText("The unblurred original is never printed.")).toBeVisible();
  const pdf = await page.pdf({ format: "A4", printBackground: true });
  writeFileSync("test-results/incident-report.pdf", pdf);
  expect(pdf.byteLength).toBeGreaterThan(5_000);
  await page.emulateMedia({ media: "screen" });
});

test("the assistant answers as a table with incidents cited, and in Urdu for an Urdu reader", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await page.goto("/assistant");
  await expect(page.getByRole("heading", { name: "Assistant" })).toBeVisible();
  // Reports open first; the questions are the second tab.
  await page.getByRole("tab", { name: "Ask a question" }).click();
  await page.getByLabel("Your question").fill("show open incidents");
  await page.getByRole("button", { name: "Ask" }).click();
  const answers = page.getByRole("list", { name: "Answers" });
  await expect(answers.getByRole("table").first()).toBeVisible({ timeout: 30_000 });
  // Cited: each incident links to its record (FR-M12-10).
  await expect(answers.getByRole("link").first()).toHaveAttribute("href", /^\/incidents\//);

  // Something it cannot answer: what it can, not a guess.
  await page.getByLabel("Your question").fill("what is the weather");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(answers.getByRole("listitem").first().getByRole("list")).toBeVisible({ timeout: 30_000 });

  // A reader whose language is Urdu is answered in Urdu, right to left.
  const me = (await (await page.request.get("/api/v1/auth/me")).json()) as { user_id: string };
  sql(`UPDATE users SET language = 'UR' WHERE user_id = '${me.user_id}'`);
  try {
    await page.getByLabel("Your question").fill("incidents by class last week");
    await page.getByRole("button", { name: "Ask" }).click();
    const urdu = answers.getByRole("listitem").first().locator("[dir=rtl]").first();
    await expect(urdu).toBeVisible({ timeout: 30_000 });
    // The period, in Urdu, whichever template the question was read as.
    await expect(urdu).toContainText("پچھلے 7 دن");
    await page.screenshot({ path: "test-results/assistant-urdu.png" });
  } finally {
    sql(`UPDATE users SET language = 'EN' WHERE user_id = '${me.user_id}'`);
  }
});

test("reports: a day, a camera and an incident, each with a summary, figures and a printed copy", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await page.goto("/assistant");
  await expect(page.getByRole("tab", { name: "Reports" })).toHaveAttribute("aria-selected", "true");
  const report = page.getByRole("article", { name: /report:/ });

  // A day: today by default.
  await page.getByRole("radio", { name: /^A day/ }).click();
  await page.getByRole("button", { name: "Make the report" }).click();
  await expect(report.getByRole("heading", { name: /^Day report: / })).toBeVisible({ timeout: 30_000 });
  await expect(report.getByRole("heading", { name: "By type and priority" })).toBeVisible();
  await expect(report.getByText("Incidents raised")).toBeVisible();
  await expectAccessible(page, [], ["main"]);

  // The printed copy is the light one, and only it shows on paper.
  await page.emulateMedia({ media: "print" });
  await expect(
    page.locator("article[data-theme=light]").getByRole("heading", { name: /^Day report: / }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Make the report" })).toBeHidden();
  await page.emulateMedia({ media: "screen" });

  // A camera, over the last week.
  await page.getByRole("radio", { name: /^A camera/ }).click();
  await page.getByLabel("Camera").selectOption({ label: "Main gate exit" });
  await page.getByRole("button", { name: "Make the report" }).click();
  await expect(report.getByRole("heading", { name: "Camera report: Main gate exit" })).toBeVisible({
    timeout: 30_000,
  });
  await expect(report.getByRole("heading", { name: "The last ten incidents" })).toBeVisible();

  // An incident, chosen from the latest.
  await page.getByRole("radio", { name: /^An incident/ }).click();
  const incident = page.getByLabel("Incident");
  await expect(incident.locator("option")).not.toHaveCount(1, { timeout: 30_000 });
  await incident.selectOption({ index: 1 });
  await page.getByRole("button", { name: "Make the report" }).click();
  await expect(report.getByRole("heading", { name: /^Incident report: / })).toBeVisible({ timeout: 30_000 });
  await expect(report.getByRole("heading", { name: "What happened, step by step" })).toBeVisible();
  await page.screenshot({ path: "test-results/report-incident.png", fullPage: true });
});
