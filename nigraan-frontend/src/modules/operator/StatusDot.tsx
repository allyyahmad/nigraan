import { cn } from "@/lib/utils";
import type { CameraStatus } from "@/data/mock";

const map: Record<CameraStatus, { color: string; label: string }> = {
  online: { color: "bg-success", label: "Online" },
  offline: { color: "bg-destructive", label: "Offline" },
  degraded: { color: "bg-warning", label: "Degraded" },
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
      <span className={cn("h-2 w-2 rounded-full", color, status === "online" && "ring-2 ring-success/30")} />
      {withLabel && <span className="text-xs font-medium">{label}</span>}
    </span>
  );
};
