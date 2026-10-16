import type { ReactNode } from "react";

import { cx } from "../cx";

/** A keyboard shortcut, drawn as a key cap so it reads as a key. */
export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cx(
        "inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-tight px-1",
        "text-[11px] font-semibold leading-none text-ink-muted ring-1 ring-inset ring-line-strong/60",
        className,
      )}
    >
      {children}
    </kbd>
  );
}
