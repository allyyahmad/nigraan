import { LoaderCircle } from "lucide-react";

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
      {state !== "playing" && state !== "paused" && (
        <span className="absolute inset-0 grid place-items-center text-caption text-ink-muted">
          {state === "error" ? (
            "Video unavailable"
          ) : (
            <LoaderCircle
              aria-label="Connecting to the camera"
              className="size-5 animate-spin [animation-duration:1.6s]"
            />
          )}
        </span>
      )}
    </>
  );
}
