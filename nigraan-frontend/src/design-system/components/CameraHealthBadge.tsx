import { LoaderCircle, Video, VideoOff, Activity } from "lucide-react";

import type { components } from "@/types/api";

import { cx } from "../cx";

export type CameraStatus = components["schemas"]["CameraStatus"];

const HEALTH = {
  HEALTHY: { label: "Healthy", icon: Video, text: "text-cam-healthy" },
  DEGRADED: { label: "Degraded", icon: Activity, text: "text-cam-degraded" },
  OFFLINE: { label: "Offline", icon: VideoOff, text: "text-cam-offline" },
} as const;

interface CameraHealthBadgeProps {
  status: CameraStatus;
  /** Tier-2 is classifying this camera's clip right now (FR-M07-12). */
  verifying?: boolean;
  className?: string;
}

/**
 * Camera health: green, ochre, grey — **never red**. A camera going offline
 * already arrives in the queue as a CAMERA_OFFLINE incident with its own
 * severity (FR-M02-04a); painting the tile red as well would spend the one
 * colour reserved for CRITICAL on a duplicate.
 */
export function CameraHealthBadge({ status, verifying = false, className }: CameraHealthBadgeProps) {
  if (verifying) {
    return (
      <span className={cx("inline-flex items-center gap-1 text-caption text-ink", className)}>
        <LoaderCircle aria-hidden className="size-3 animate-spin [animation-duration:1.6s]" />
        Verifying
      </span>
    );
  }
  const meta = HEALTH[status];
  const Icon = meta.icon;
  return (
    <span
      data-status={status}
      className={cx("inline-flex items-center gap-1 text-caption font-medium", meta.text, className)}
    >
      <Icon aria-hidden className="size-3" strokeWidth={2} />
      {meta.label}
    </span>
  );
}
