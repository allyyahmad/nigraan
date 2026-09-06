import { AlertTriangle, Maximize2, Video, WifiOff } from "lucide-react";

import { cn } from "@/lib/utils";
import { StatusDot } from "./StatusDot";
import { crimeLabel } from "./view";
import type { CameraView, IncidentView } from "./view";

interface Props {
  camera: CameraView;
  alert?: IncidentView;
  onFocus?: (cam: CameraView) => void;
}

/**
 * One camera in the grid.
 *
 * **The grid does not stream, and that is the specified design.** M07-R1 names
 * the failure — a wall of simultaneous streams hits the browser's per-origin
 * connection limit — and the mitigation is *"off-screen tiles paused; HLS
 * upgrade for the focused view"*. `TECH_STACK_REVIEW` §6.9 says the same:
 * HLS is reserved for the focused view. This tile previously ran an HLS player
 * per camera against a `streamUrl` the contract does not have.
 *
 * It also showed a stock CCTV photograph as the poster. On a dashboard reading
 * live data, a still photograph of somebody else's car park is indistinguishable
 * from this camera's own feed — so the tile now shows what it actually knows:
 * health, name, and whether an incident is open on it.
 */
export const CameraTile = ({ camera, alert, onFocus }: Props) => {
  const offline = camera.status === "OFFLINE";

  return (
    <div
      className={cn(
        "group relative overflow-hidden rounded-sm border border-border bg-black shadow-card",
        alert && "pulse-ring",
      )}
    >
      <button onClick={() => onFocus?.(camera)} className="block w-full" aria-label={`Focus ${camera.name}`}>
        <div className="relative aspect-video w-full">
          {offline ? (
            <div className="flex h-full w-full flex-col items-center justify-center bg-muted text-muted-foreground">
              <WifiOff className="mb-2 h-6 w-6" />
              <span className="font-mono text-xs">SIGNAL LOST</span>
            </div>
          ) : (
            <div
              className={cn(
                "flex h-full w-full flex-col items-center justify-center gap-1 bg-surface-muted",
                camera.status === "DEGRADED" && "opacity-80",
              )}
            >
              <Video className="h-5 w-5 text-muted-foreground" />
              <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Open to view
              </span>
              <div className="absolute inset-0 scanlines pointer-events-none" />
            </div>
          )}

          {/* Top overlay */}
          <div className="absolute left-0 right-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/70 to-transparent px-2 py-1.5 text-[10px] text-white">
            <div className="flex min-w-0 items-center gap-1.5">
              <StatusDot status={camera.status} />
              <span className="truncate font-semibold">{camera.name}</span>
            </div>
            <span className="shrink-0 font-mono text-white/70">{camera.status}</span>
          </div>

          {/* Bottom overlay */}
          <div className="absolute bottom-0 left-0 right-0 flex items-center justify-between bg-gradient-to-t from-black/70 to-transparent px-2 py-1.5 text-[10px] text-white/80">
            <span className="font-mono">
              {camera.openIncidents > 0
                ? `${camera.openIncidents} open`
                : camera.zone_id
                  ? "Zoned"
                  : "No zone"}
            </span>
            <Maximize2 className="h-3.5 w-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
          </div>

          {alert && (
            <div className="absolute left-2 top-7 inline-flex items-center gap-1 rounded-sm bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground shadow-popup">
              <AlertTriangle className="h-3 w-3" />
              {crimeLabel(alert.crime_class)}
            </div>
          )}
        </div>
      </button>
    </div>
  );
};
