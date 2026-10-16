import { useEffect, useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { IncidentView, CameraView as Camera } from "./view";
import { Button } from "@/components/ui/button";
import { Loader2, Maximize, Pause, Play, Volume2, VolumeX, WifiOff } from "lucide-react";
import { StatusDot } from "./StatusDot";
import { crimeLabel } from "./utils";
import { useHls } from "@/domains/cameras/useHls";

export const FocusedCameraDialog = ({
  camera,
  alert,
  onClose,
}: {
  camera: Camera | null;
  alert?: IncidentView;
  onClose: () => void;
}) => {
  const offline = camera?.status === "OFFLINE";
  // **No live view yet, and not for want of a player.** M07-R1 puts HLS
  // exactly here — "HLS upgrade for the focused view" — and the RTSP simulator
  // now serves HLS. What is missing is a way to *address* a camera's stream:
  // `CameraOut` exposes no playback key, correctly, because the RTSP URL is
  // encrypted and carries credentials that must never reach a browser.
  //
  // Inventing one from a naming convention would work against the simulator
  // and break against real cameras. Recorded as drift item **D35**; the fix is
  // a `stream_key` on `CameraOut` that the gateway understands.
  const { videoRef, state } = useHls({ src: undefined, enabled: false });
  const [paused, setPaused] = useState(false);
  const [muted, setMuted] = useState(true);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    v.muted = muted;
  }, [muted, videoRef]);

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      v.play().catch(() => undefined);
      setPaused(false);
    } else {
      v.pause();
      setPaused(true);
    }
  };

  const enterFullscreen = () => videoRef.current?.requestFullscreen?.().catch(() => undefined);

  if (!camera) return null;
  const showSpinner = !offline && (state === "loading" || state === "stalled");
  const errored = !offline && state === "error";

  return (
    <Dialog open={!!camera} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-5xl border-border bg-surface p-0">
        <DialogHeader className="border-b border-border px-4 py-3">
          <DialogTitle className="flex items-center gap-3 text-base">
            <StatusDot status={camera.status} />
            <span className="font-mono">{camera.camera_id}</span>
            <span>· {camera.name}</span>
            <span className="ml-auto font-mono text-xs text-muted-foreground">
              {camera.area ?? "No area"}
            </span>
          </DialogTitle>
        </DialogHeader>
        <div className="relative aspect-video w-full overflow-hidden bg-video">
          {offline ? (
            <div className="flex h-full w-full flex-col items-center justify-center text-muted-foreground">
              <WifiOff className="mb-2 h-8 w-8" />
              <span className="font-mono text-xs">SIGNAL LOST</span>
            </div>
          ) : (
            <>
              <video
                ref={videoRef}
                muted
                playsInline
                autoPlay

                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 scanlines pointer-events-none" />
              {showSpinner && (
                <div className="absolute inset-0 flex items-center justify-center bg-video/30">
                  <Loader2 className="h-6 w-6 animate-spin text-on-video/80" />
                </div>
              )}
              {errored && (
                <div className="absolute inset-0 flex flex-col items-center justify-center bg-video/60 text-on-video/80">
                  <WifiOff className="mb-1 h-6 w-6" />
                  <span className="font-mono text-xs">STREAM UNAVAILABLE</span>
                </div>
              )}
            </>
          )}
          {alert && (
            <div className="absolute left-1/2 top-1/3 -translate-x-1/2 rounded-sm border-2 border-destructive bg-destructive/10 px-3 py-1.5 text-xs font-bold text-destructive-foreground shadow-popup">
              <span className="rounded-sm bg-destructive px-1.5 py-0.5">
                {crimeLabel(alert.crime_class)} · {Math.round(alert.confidence * 100)}%
              </span>
            </div>
          )}
          <div className="absolute right-3 top-3 flex items-center gap-2 font-mono text-xs text-on-video">
            <span className="rounded-sm bg-video/60 px-2 py-0.5">1280×720 · 20fps</span>
            <span className="inline-flex items-center gap-1 rounded-sm bg-video/60 px-2 py-0.5">
              <span
                className={
                  state === "playing"
                    ? "h-1.5 w-1.5 animate-blink rounded-full bg-destructive"
                    : "h-1.5 w-1.5 rounded-full bg-on-video/40"
                }
              />
              {state === "playing" ? "LIVE" : "REC"}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2 border-t border-border bg-surface-muted px-4 py-2">
          <Button
            size="sm"
            variant="ghost"
            className="h-8 w-8 p-0"
            onClick={togglePlay}
            aria-label={paused ? "Play" : "Pause"}
          >
            {paused ? <Play className="h-4 w-4" /> : <Pause className="h-4 w-4" />}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            className="h-8 w-8 p-0"
            onClick={() => setMuted((m) => !m)}
            aria-label={muted ? "Unmute" : "Mute"}
          >
            {muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
          </Button>
          <div className="ml-2 font-mono text-xs text-muted-foreground">
            Live · {new Date().toLocaleTimeString("en-GB", { hour12: false })}
          </div>
          <Button size="sm" variant="outline" className="ml-auto h-8 gap-1.5" onClick={enterFullscreen}>
            <Maximize className="h-3.5 w-3.5" /> Fullscreen
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
