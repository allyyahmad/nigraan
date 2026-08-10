import { cn } from "@/lib/utils";
import type { AlertPriority } from "@/data/mock";

const styles: Record<AlertPriority, string> = {
  CRITICAL: "bg-destructive text-destructive-foreground ring-1 ring-destructive/50",
  HIGH: "bg-destructive text-destructive-foreground",
  MEDIUM: "bg-warning text-warning-foreground",
  LOW: "bg-muted text-muted-foreground",
};

export const PriorityBadge = ({ priority, className }: { priority: AlertPriority; className?: string }) => (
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
