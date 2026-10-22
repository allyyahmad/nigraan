import { useEffect, useState } from "react";

import { Button, CLASS_LABEL, Kbd } from "@/design-system";

import type { Held } from "./useHeldDismissal";

/** The undo strip: what is being dismissed, the seconds left, and Undo (U). */
export function HeldDismissalStrip({ held, onUndo }: { held: Held; onUndo: () => void }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, []);
  const left = Math.max(0, Math.ceil((held.until - now) / 1000));
  return (
    <div
      role="status"
      className="flex items-center gap-3 border-b border-line bg-raised px-4 py-2 text-label"
    >
      <span className="min-w-0 flex-1">
        Dismissing {CLASS_LABEL[held.incident.crime_class]} at {held.where}.{" "}
        <span className="text-ink-muted">
          Sent in <span className="font-data tabular-nums">{left}</span> s.
        </span>
      </span>
      <Button size="sm" onClick={onUndo}>
        Undo <Kbd>U</Kbd>
      </Button>
    </div>
  );
}
