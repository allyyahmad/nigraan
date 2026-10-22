import { ChevronDown } from "lucide-react";
import type { SelectHTMLAttributes } from "react";

import { cx } from "../cx";
import { FIELD } from "./Field";

interface Props extends SelectHTMLAttributes<HTMLSelectElement> {
  /** Sizes the control; the select fills it. */
  className?: string;
}

/**
 * A native select in the field's look. The browser's own arrow sits against
 * the border and differs by browser and theme, so it is hidden and drawn
 * inside the padding instead; the list itself stays native, keyboard and
 * screen reader included.
 */
export function Select({ className, children, ...rest }: Props) {
  return (
    <div className={cx("relative", className)}>
      <select {...rest} className={cx(FIELD, "cursor-pointer appearance-none pr-10")}>
        {children}
      </select>
      <ChevronDown
        aria-hidden
        className={cx(
          "pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted",
          rest.disabled && "opacity-60",
        )}
      />
    </div>
  );
}
