import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/** WCAG 2.2 AA, the bar FRONTEND_PLAN.md §5 sets for every screen. */
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/**
 * Fail with a readable list (rule, impact, the first few offending elements)
 * rather than axe's full report.
 */
export async function expectAccessible(page: Page, extraTags: string[] = []): Promise<void> {
  const { violations } = await new AxeBuilder({ page }).withTags([...WCAG, ...extraTags]).analyze();
  const summary = violations.map(
    (v) =>
      `[${v.impact}] ${v.id}: ${v.help}\n    ${v.nodes
        .slice(0, 3)
        .map((n) => n.target.join(" "))
        .join("\n    ")}`,
  );
  expect(summary, "axe-core violations").toEqual([]);
}
