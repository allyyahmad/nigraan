import { useHls } from "@/domains/cameras/useHls";

/**
 * A camera's live video (F3, scene 1; FR-M07-01, B14): HLS relayed by the API
 * on the page's own origin and session, never the camera's own address. Paused
 * while scrolled out of view, so a full grid does not decode feeds nobody sees.
 */
export function LiveVideo({ cameraId, name }: { cameraId: string; name: string }) {
  const { videoRef, state } = useHls({
    src: `/api/v1/cameras/${cameraId}/live/index.m3u8`,
    pauseOffscreen: true,
  });
  return (
    <>
      <video
        ref={videoRef}
        muted
        playsInline
        aria-label={`${name}, live`}
        className="absolute inset-0 h-full w-full object-cover"
      />
      {/* No spinner while it connects: the pipeline's frames (GridFrame, under
          this element) already show the camera, and a spinner turning over a
          moving picture read as a stuck screen. If the smooth stream fails, a
          small note says the picture is the frame feed. */}
      {state === "error" && (
        <span className="absolute bottom-8 right-2 rounded-tight bg-video/70 px-1.5 py-0.5 text-caption text-on-video">
          Frame feed (smooth video unavailable)
        </span>
      )}
    </>
  );
}
