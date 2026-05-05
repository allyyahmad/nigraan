import { cn } from "@/lib/utils";
import type { Camera, Alert } from "@/data/mock";
import { StatusDot } from "./StatusDot";
import { Maximize2, AlertTriangle, WifiOff } from "lucide-react";
import { crimeLabel } from "./utils";

interface Props {
  camera: Camera;
  alert?: Alert;
  onFocus?: (cam: Camera) => void;
}

export const CameraTile = ({ camera, alert, onFocus }: Props) => {
  const offline = camera.status === "offline";
  return (
    <div
      className={cn(
        "group relative overflow-hidden rounded-sm border border-border bg-black shadow-card",
        alert && "pulse-ring"
      )}
    >
      <button
        onClick={() => onFocus?.(camera)}
        className="block w-full"
        aria-label={`Focus ${camera.id}`}
      >
        <div className="relative aspect-video w-full">
          {offline ? (
            <div className="flex h-full w-full flex-col items-center justify-center bg-muted text-muted-foreground">
              <WifiOff className="mb-2 h-6 w-6" />
              <span className="font-mono text-xs">SIGNAL LOST</span>
            </div>
          ) : (
            <>
              <img
                src={camera.thumbnail}
                alt={camera.name}
                loading="lazy"
                className={cn("h-full w-full object-cover", camera.status === "degraded" && "opacity-80")}
              />
              <div className="absolute inset-0 scanlines pointer-events-none" />
            </>
          )}

          {/* Top overlay */}
          <div className="absolute left-0 right-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/70 to-transparent px-2 py-1.5 text-[10px] text-white">
            <div className="flex items-center gap-1.5">
              <StatusDot status={camera.status} />
              <span className="font-mono font-semibold">{camera.id}</span>
              <span className="text-white/70">· {camera.name}</span>
            </div>
            <div className="flex items-center gap-2 font-mono">
              {!offline && <span className="text-white/70">{camera.fps}fps</span>}
              <span className="inline-flex items-center gap-1">
                <span className="h-1.5 w-1.5 animate-blink rounded-full bg-destructive" />
                <span className="font-bold text-destructive">REC</span>
              </span>
            </div>
          </div>

          {/* Bottom overlay */}
          <div className="absolute bottom-0 left-0 right-0 flex items-center justify-between bg-gradient-to-t from-black/70 to-transparent px-2 py-1.5 text-[10px] text-white/80">
            <span className="font-mono">{camera.zone}</span>
            <Maximize2 className="h-3.5 w-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
          </div>

          {alert && (
            <div className="absolute left-2 top-7 inline-flex items-center gap-1 rounded-sm bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground shadow-popup">
              <AlertTriangle className="h-3 w-3" />
              {crimeLabel(alert.crimeType)} · {Math.round(alert.confidence * 100)}%
            </div>
          )}
        </div>
      </button>
    </div>
  );
};