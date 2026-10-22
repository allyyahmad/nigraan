import { useEffect } from "react";

import { getSocket } from "@/realtime/socket";

/** Ask for frames of the cameras on screen, now and every five seconds while they are. */
export function useWatchCameras(cameraIds: string[]): void {
  const key = cameraIds.join(",");
  useEffect(() => {
    const socket = getSocket();
    const ids = key ? key.split(",") : [];
    const watch = () => socket.emit("live:watch", ids);
    watch();
    socket.on("connect", watch);
    const timer = window.setInterval(watch, 5000);
    return () => {
      window.clearInterval(timer);
      socket.off("connect", watch);
      socket.emit("live:watch", []);
    };
  }, [key]);
}
