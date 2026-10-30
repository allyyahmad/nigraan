import { describe, expect, it } from "vitest";

import config from "../../tailwind.config.js?raw";
import { RADII, TYPE_ROLES, cx } from "./cx";

/** The keys of a block such as `fontSize: { … }` in the Tailwind config. */
function keysOf(block: string): string[] {
  const body = config.match(new RegExp(`${block}:\\s*\\{([\\s\\S]*?)\\n\\s{6}\\}`))?.[1] ?? "";
  return [...body.matchAll(/^\s{8}"?([\w-]+)"?:/gm)].map((m) => m[1]);
}

describe("cx", () => {
  it("keeps a type role and a colour together", () => {
    expect(cx("text-label text-ink-muted")).toBe("text-label text-ink-muted");
  });

  it("lets a later type role, colour or radius win over an earlier one", () => {
    expect(cx("text-label", "text-body")).toBe("text-body");
    expect(cx("text-ink", "text-sev-high")).toBe("text-sev-high");
    expect(cx("rounded-soft", "rounded-tight")).toBe("rounded-tight");
    expect(cx("h-9 px-3.5", "h-7")).toBe("px-3.5 h-7");
  });

  it("knows every type role and radius the Tailwind config defines", () => {
    expect(keysOf("fontSize")).toEqual([...TYPE_ROLES]);
    expect(keysOf("borderRadius")).toEqual(expect.arrayContaining([...RADII]));
  });
});
