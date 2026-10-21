import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/** WCAG 2.2 AA, the bar FRONTEND_PLAN.md §5 sets for every screen. */
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/**
 * Fail with a readable list (rule, impact, the first few offending elements)
 * rather than axe's full report.
 */
export async function expectAccessible(
  page: Page,
  extraTags: string[] = [],
  include: string[] = [],
): Promise<void> {
  let builder = new AxeBuilder({ page }).withTags([...WCAG, ...extraTags]);
  // Scoped to the parts a test owns, when the rest of the page predates the
  // design system and is replaced by a later phase.
  for (const selector of include) builder = builder.include(selector);
  const { violations } = await builder.analyze();
  const summary = violations.map(
    (v) =>
      `[${v.impact}] ${v.id}: ${v.help}\n    ${v.nodes
        .slice(0, 3)
        .map((n) => n.target.join(" "))
        .join("\n    ")}`,
  );
  expect(summary, "axe-core violations").toEqual([]);
}
