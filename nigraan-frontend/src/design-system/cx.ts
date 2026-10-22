/**
 * Class joining for the whole app: `clsx`, then `tailwind-merge` told about
 * this design system's own utilities, so a later class wins over an earlier
 * one of the same kind (`cx("h-9", "h-7")` is `"h-7"`).
 *
 * Out of the box, `tailwind-merge` does not know the type roles. Measured in F0:
 * `twMerge("text-label text-ink-muted")` returned `"text-ink-muted"`, silently
 * discarding the size, because both start with `text-` and an unknown value is
 * taken for a colour. Registering the roles as font sizes and the radii as
 * radii fixes that; `cx.test.ts` keeps this list equal to `tailwind.config.js`.
 */

import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/** The `fontSize` keys in `tailwind.config.js`. */
export const TYPE_ROLES = ["caption", "label", "body", "body-lg", "title", "headline", "display"] as const;

/** The custom `borderRadius` keys in `tailwind.config.js`. */
export const RADII = ["tight", "soft"] as const;

const merge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [{ text: [...TYPE_ROLES] }],
      rounded: [{ rounded: [...RADII] }],
    },
  },
});

export function cx(...inputs: ClassValue[]): string {
  return merge(clsx(inputs));
}
