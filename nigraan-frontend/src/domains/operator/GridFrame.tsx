import { LoaderCircle } from "lucide-react";

import { cx } from "@/design-system";
import { useEffect, useRef, useState } from "react";

import { getSocket } from "@/realtime/socket";

/**
 * A grid tile's picture (F3, scene 1; FR-M07-01, risk M07-R1): the camera's
 * frames, five a second, over the console's one socket, drawn straight into
 * an `<img>` without a React render per frame. HLS is kept for the camera
 * shown full size; a grid of HLS streams took the browser's six connections
 * and left the operator's own requests waiting behind video.
 */
/** A live tile gets five frames a second; this long without one is an outage. */
const NO_PICTURE_AFTER_MS = 10_000;

export function GridFrame({ cameraId, name }: { cameraId: string; name: string }) {
  const img = useRef<HTMLImageElement | null>(null);
  const [first, setFirst] = useState(false);
  const [silent, setSilent] = useState(false);

  useEffect(() => {
    const socket = getSocket();
    let url: string | null = null;
    let last = Date.now();
    const onFrame = (frame: { camera_id: string; jpeg: ArrayBuffer }) => {
      if (frame.camera_id !== cameraId || !img.current) return;
      const next = URL.createObjectURL(new Blob([frame.jpeg], { type: "image/jpeg" }));
      img.current.src = next;
      if (url) URL.revokeObjectURL(url);
      url = next;
      setFirst(true);
      last = Date.now();
      setSilent(false);
    };
    socket.on("live:frame", onFrame);
    // Frames stop arriving when the pipeline does, and its last word on the
    // camera's health was "Healthy", so only this end can notice.
    const timer = window.setInterval(() => {
      if (Date.now() - last > NO_PICTURE_AFTER_MS) setSilent(true);
    }, 2000);
    return () => {
      window.clearInterval(timer);
      socket.off("live:frame", onFrame);
      if (url) URL.revokeObjectURL(url);
    };
  }, [cameraId]);

  return (
    <>
      {/* Hidden until a frame arrives: an <img> with no source draws its alt
          text and a broken-image icon over the tile's own labels. */}
      <img
        ref={img}
        alt={`${name}, live`}
        className={cx("absolute inset-0 h-full w-full object-cover", !first && "invisible")}
      />
      {silent && (
        <span className="absolute inset-0 grid place-items-center bg-video/85 px-2 text-center text-caption text-on-video">
          No live picture. The video pipeline is not sending frames.
        </span>
      )}
      {!first && !silent && (
        <span className="absolute inset-0 grid place-items-center text-ink-muted">
          <LoaderCircle
            aria-label="Connecting to the camera"
            className="size-5 animate-spin [animation-duration:1.6s]"
          />
        </span>
      )}
    </>
  );
}
