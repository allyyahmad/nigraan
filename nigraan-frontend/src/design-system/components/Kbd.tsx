import type { ReactNode } from "react";

import { cx } from "../cx";

/** A keyboard shortcut, in the data face so it reads as a key, not a word. */
export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cx(
        "inline-flex h-4 min-w-4 items-center justify-center rounded-tight px-1",
        "font-data text-[10px] leading-none text-ink-muted ring-1 ring-inset ring-line-strong/60",
        className,
      )}
    >
      {children}
    </kbd>
  );
}
