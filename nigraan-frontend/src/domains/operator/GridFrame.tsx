import { LoaderCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { getSocket } from "@/realtime/socket";

/**
 * A grid tile's picture (F3, scene 1; FR-M07-01, risk M07-R1): the camera's
 * frames, five a second, over the console's one socket, drawn straight into
 * an `<img>` without a React render per frame. HLS is kept for the camera
 * shown full size; a grid of HLS streams took the browser's six connections
 * and left the operator's own requests waiting behind video.
 */
export function GridFrame({ cameraId, name }: { cameraId: string; name: string }) {
  const img = useRef<HTMLImageElement | null>(null);
  const [first, setFirst] = useState(false);

  useEffect(() => {
    const socket = getSocket();
    let url: string | null = null;
    const onFrame = (frame: { camera_id: string; jpeg: ArrayBuffer }) => {
      if (frame.camera_id !== cameraId || !img.current) return;
      const next = URL.createObjectURL(new Blob([frame.jpeg], { type: "image/jpeg" }));
      img.current.src = next;
      if (url) URL.revokeObjectURL(url);
      url = next;
      setFirst(true);
    };
    socket.on("live:frame", onFrame);
    return () => {
      socket.off("live:frame", onFrame);
      if (url) URL.revokeObjectURL(url);
    };
  }, [cameraId]);

  return (
    <>
      <img ref={img} alt={`${name}, live`} className="absolute inset-0 h-full w-full object-cover" />
      {!first && (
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
