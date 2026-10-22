import { cx } from "../cx";
import { SEVERITY, type Priority } from "../severity";

interface SeverityBadgeProps {
  priority: Priority;
  /** `sm` for dense rows, `md` for headers and dialogs. */
  size?: "sm" | "md";
  className?: string;
}

/**
 * Priority as shape + label + weight, never colour alone (NFR-USA-6).
 * See `severity.ts` for why each level looks the way it does.
 */
export function SeverityBadge({ priority, size = "sm", className }: SeverityBadgeProps) {
  const meta = SEVERITY[priority];
  const Icon = meta.icon;
  return (
    <span
      data-priority={priority}
      className={cx(
        "inline-flex shrink-0 items-center rounded-tight uppercase tracking-[0.06em]",
        size === "sm" ? "gap-1 px-1.5 py-0.5 text-caption" : "gap-1.5 px-2 py-1 text-label",
        meta.badge,
        className,
      )}
    >
      <Icon
        aria-hidden
        data-icon={meta.icon.displayName}
        className={size === "sm" ? "size-3" : "size-3.5"}
        strokeWidth={2}
      />
      {meta.label}
    </span>
  );
}
