import { Video, VideoOff } from "lucide-react";
import type { ReactNode } from "react";

import { cx } from "../cx";
import type { Priority } from "../severity";
import { CameraHealthBadge, type CameraStatus } from "./CameraHealthBadge";

interface CameraTileProps {
  name: string;
  status: CameraStatus;
  /** Tier-2 is classifying this camera's clip (FR-M07-12). */
  verifying?: boolean;
  /** An open CRITICAL or HIGH incident on this camera outlines the tile. */
  alert?: Extract<Priority, "CRITICAL" | "HIGH"> | null;
  /** The frame — a live `<video>` or a snapshot `<img>` in the console. */
  children?: ReactNode;
  /** Shown over the frame: wall-clock time of the last frame, 24-hour PKT. */
  timestamp?: string;
  /** What is wrong, in words, when the camera is not healthy. */
  detail?: string;
}

/**
 * One camera in the grid (FR-M07-01). 16:9, a solid caption bar rather than a
 * gradient scrim — a scrim lowers contrast exactly where the camera name sits.
 * An alert outlines the tile in the severity colour, at 2px, with no glow: the
 * queue and the CRITICAL dialog are where alarms speak; the tile only says
 * *which camera*.
 *
 * The frame is dark in both themes: it re-scopes the tokens with
 * `data-theme="dark"`, so the video well, its chips and the no-signal text use
 * the dark values (contrast-checked like the rest). Night footage is mostly
 * black; a light letterbox around it flares, and in the light theme every
 * feed would sit in a pale frame.
 */
export function CameraTile({
  name,
  status,
  verifying = false,
  alert = null,
  children,
  timestamp,
  detail,
}: CameraTileProps) {
  const offline = status === "OFFLINE";
  return (
    <figure data-status={status} className="relative overflow-hidden rounded-soft">
      <div data-theme="dark" className="relative aspect-video bg-canvas">
        {offline ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-1.5 text-cam-offline">
            <VideoOff aria-hidden className="size-6" strokeWidth={1.5} />
            <span className="text-caption">{detail ?? "No signal"}</span>
          </div>
        ) : (
          (children ?? (
            <div className="absolute inset-0 flex items-center justify-center text-ink-muted/40">
              <Video aria-hidden className="size-6" strokeWidth={1.5} />
            </div>
          ))
        )}
        {timestamp && !offline && (
          <span className="absolute bottom-1.5 left-2 rounded-tight bg-canvas/80 px-1 font-data text-caption tabular-nums text-ink">
            {timestamp}
          </span>
        )}
        {/* Inside the frame, not a row beneath it: an extra row made a degraded
            tile taller than its neighbours and left empty strips across the
            whole grid row. */}
        {status === "DEGRADED" && detail && !verifying && (
          <span className="absolute bottom-1.5 right-2 rounded-tight bg-canvas/80 px-1 font-data text-caption tabular-nums text-cam-degraded">
            {detail}
          </span>
        )}
      </div>
      <figcaption className="flex items-center justify-between gap-2 border-t border-line bg-panel px-2 py-1.5">
        <span className="stretch-condensed truncate text-label font-medium text-ink">{name}</span>
        <CameraHealthBadge status={status} verifying={verifying} />
      </figcaption>
      {/* The outline is drawn last, as an overlay. As an inset ring on the
          figure it was painted *beneath* the caption bar's background, so the
          alert outline stopped short at the caption — seen in the specimen. */}
      <span
        aria-hidden
        className={cx(
          "pointer-events-none absolute inset-0 rounded-soft ring-inset",
          alert === "CRITICAL" && "ring-2 ring-sev-critical",
          alert === "HIGH" && "ring-2 ring-sev-high",
          !alert && status === "DEGRADED" && "ring-1 ring-cam-degraded/60",
          !alert && status !== "DEGRADED" && "ring-1 ring-line",
        )}
      />
    </figure>
  );
}
