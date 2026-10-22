import type { ReactNode } from "react";

import { cx } from "../cx";

/**
 * A form control's look, shared by every form (sign-in, the administrator's
 * screens): a filled panel, a control border that clears 3:1 (`line-strong`),
 * and the focus ring.
 */
export const FIELD =
  "h-10 w-full rounded-soft bg-panel px-3 text-body text-ink placeholder:text-ink-muted ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus disabled:opacity-60";

interface Props {
  id: string;
  label: string;
  /** Under the control: what the field is for, or the rule it must meet. */
  hint?: ReactNode;
  /** Why the value was refused; replaces the hint and is announced. */
  error?: string | null;
  children: ReactNode;
  className?: string;
}

/** A label above its control, with a hint or an error below it. */
export function Field({ id, label, hint, error, children, className }: Props) {
  return (
    <div className={cx("space-y-1.5", className)}>
      <label htmlFor={id} className="block text-label font-medium">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-caption text-sev-high">
          {error}
        </p>
      ) : hint ? (
        <div id={`${id}-hint`} className="text-caption text-ink-muted">
          {hint}
        </div>
      ) : null}
    </div>
  );
}
