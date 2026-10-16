import { cn } from "@/lib/utils";
import type { Priority } from "@/types";

/**
 * CRITICAL is visually distinct from HIGH, not merely a shade darker.
 *
 * They mean different things operationally (BDR-008): CRITICAL was created
 * already verified and dispatched, HIGH is sitting in two queues waiting for
 * somebody. An operator scanning the queue has to tell them apart at a glance.
 */
const styles: Record<Priority, string> = {
  CRITICAL: "bg-destructive text-destructive-foreground ring-2 ring-destructive/60 animate-pulse",
  HIGH: "bg-destructive text-destructive-foreground",
  MEDIUM: "bg-warning text-warning-foreground",
  LOW: "bg-muted text-muted-foreground",
};

export const PriorityBadge = ({ priority, className }: { priority: Priority; className?: string }) => (
  <span
    className={cn(
      "inline-flex items-center rounded-sm px-1.5 py-0.5 text-[10px] font-bold tracking-wider uppercase",
      styles[priority],
      className,
    )}
  >
    {priority}
  </span>
);
