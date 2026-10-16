/**
 * Interface text follows the voice rules in DESIGN_SYSTEM.md §10, checked here
 * rather than trusted to review.
 *
 * No em or en dashes in anything a user can read: they are the most
 * recognisable mark of generated copy, and a full stop, comma, colon or "at"
 * says the same thing plainly. Every string literal, template and JSX text
 * node is checked by parsing the source; comments are not interface text and
 * are left alone. F1 widens the glob from the design system to all of `src`.
 */

import ts from "typescript";
import { describe, expect, it } from "vitest";

const SOURCES = import.meta.glob<string>(["./**/*.{ts,tsx}", "!./**/*.test.{ts,tsx}"], {
  query: "?raw",
  import: "default",
  eager: true,
});

const DASH = /[–—]/;

function dashedText(path: string, source: string): string[] {
  const file = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const found: string[] = [];
  const visit = (node: ts.Node) => {
    if (
      ts.isStringLiteral(node) ||
      ts.isNoSubstitutionTemplateLiteral(node) ||
      ts.isTemplateHead(node) ||
      ts.isTemplateMiddle(node) ||
      ts.isTemplateTail(node) ||
      ts.isJsxText(node)
    ) {
      if (DASH.test(node.text)) {
        const { line } = file.getLineAndCharacterOfPosition(node.getStart());
        found.push(`${path}:${line + 1}  ${node.text.trim().slice(0, 80)}`);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return found;
}

describe("interface copy", () => {
  it("scans the design system's sources", () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(10);
  });

  it("has no em or en dashes in any user-visible string", () => {
    const offenders = Object.entries(SOURCES).flatMap(([path, source]) => dashedText(path, source));
    expect(offenders).toEqual([]);
  });

  it("catches a dash in JSX text, a string and a template", () => {
    const sample = 'const a = "x — y"; const b = `p ${a} – q`; const c = <p>one — two</p>;';
    expect(dashedText("sample.tsx", sample)).toHaveLength(3);
  });
});
