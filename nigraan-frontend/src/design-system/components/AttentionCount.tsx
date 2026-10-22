import { cx } from "../cx";

/**
 * How many things behind a tab need someone, drawn on the tab (FR-M13-16).
 * Amber, the "needs you" hue; red stays CRITICAL's. It stays until the cause
 * is fixed, not until the tab is opened: a count that cleared on a visit would
 * let a locked account go unnoticed. Without a count, a dot says a state
 * needs someone (the internet link down). Hidden from assistive technology:
 * the tab's own name says it in words.
 */
export function AttentionCount({ count, className }: { count?: number; className?: string }) {
  if (count === 0) return null;
  return (
    <span
      aria-hidden
      className={cx(
        "inline-flex items-center justify-center rounded-full bg-sev-high font-data font-semibold leading-none text-canvas",
        count === undefined ? "size-2" : "h-[18px] min-w-[18px] px-1 text-[11px] tabular-nums",
        className,
      )}
    >
      {count !== undefined && (count > 99 ? "99+" : count)}
    </span>
  );
}
