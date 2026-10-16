/**
 * Class joining for the design system — `clsx`, deliberately without
 * `tailwind-merge`.
 *
 * The app's `cn()` runs `twMerge`, which does not know this system's type
 * roles: measured, `twMerge("text-label text-ink-muted")` returns
 * `"text-ink-muted"`, silently discarding the size because both start with
 * `text-`. Until F1 configures `extendTailwindMerge` with the roles and token
 * names, the primitives join classes without merging, and never pass
 * conflicting utilities in the first place.
 */

export { clsx as cx } from "clsx";
