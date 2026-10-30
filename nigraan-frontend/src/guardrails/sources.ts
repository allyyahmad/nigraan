/**
 * The app's own source, read for the guardrail tests (FRONTEND_PLAN.md §4).
 *
 * Every `.ts` and `.tsx` file under `src`, except tests and the generated API
 * types. Reading the text and walking it with the TypeScript parser lets each
 * guardrail look only at what a user can see or what the browser will load,
 * and never at comments.
 */

import ts from "typescript";

export const SOURCES: Record<string, string> = import.meta.glob<string>(
  ["/src/**/*.{ts,tsx}", "!/src/**/*.test.{ts,tsx}", "!/src/types/api.ts"],
  { query: "?raw", import: "default", eager: true },
);

export const STYLESHEETS: Record<string, string> = import.meta.glob<string>("/src/**/*.css", {
  query: "?raw",
  import: "default",
  eager: true,
});

export interface Text {
  line: number;
  text: string;
}

/** Every string literal, template piece and JSX text node in a source file. */
export function textsIn(path: string, source: string): Text[] {
  const file = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const found: Text[] = [];
  const visit = (node: ts.Node) => {
    if (
      ts.isStringLiteral(node) ||
      ts.isNoSubstitutionTemplateLiteral(node) ||
      ts.isTemplateHead(node) ||
      ts.isTemplateMiddle(node) ||
      ts.isTemplateTail(node) ||
      ts.isJsxText(node)
    ) {
      found.push({ line: file.getLineAndCharacterOfPosition(node.getStart()).line + 1, text: node.text });
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return found;
}
