import { cn } from "@/lib/utils";
import type { CameraStatus } from "@/types";

/**
 * Camera health, in the backend's vocabulary.
 *
 * `HEALTHY | DEGRADED | OFFLINE` — not `online | offline | degraded`. The old
 * fixture used the latter and the two disagreed in meaning as well as spelling:
 * `degraded` there was a frame-rate observation the UI computed, and here it is
 * a health state the backend owns (FR-M02-03).
 */
const map: Record<CameraStatus, { color: string; label: string }> = {
  HEALTHY: { color: "bg-success", label: "Healthy" },
  DEGRADED: { color: "bg-warning", label: "Degraded" },
  OFFLINE: { color: "bg-destructive", label: "Offline" },
};

export const StatusDot = ({
  status,
  withLabel = false,
  className,
}: {
  status: CameraStatus;
  withLabel?: boolean;
  className?: string;
}) => {
  const { color, label } = map[status];
  return (
    <span className={cn("inline-flex items-center gap-1.5", className)}>
      <span className={cn("h-2 w-2 rounded-full", color, status === "HEALTHY" && "ring-2 ring-success/30")} />
      {withLabel && <span className="text-xs font-medium">{label}</span>}
    </span>
  );
};
