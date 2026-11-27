import { useCallback, useEffect, useRef, useState } from "react";

import { useRealtimeEvent } from "@/realtime/useRealtime";

/** The pipeline's `camera:verifying` event (FR-M07-12). */
export const CAMERA_VERIFYING = "camera:verifying";

interface VerifyingPayload {
  camera_id: string;
  verifying: boolean;
}

/**
 * Which cameras Tier-2 is classifying right now (FR-M07-12), so the tile shows
 * the ~2 s gap between "the pipeline is worried" and "here is the alert"
 * instead of looking like a quiet camera.
 *
 * **A lost "done" must not leave a tile verifying forever.** Tier-2's budget
 * is seconds; a pipeline restart or a dropped socket message between the two
 * events would otherwise freeze the badge, so each "on" expires by itself.
 */
export const VERIFYING_EXPIRES_MS = 20_000;

export function useVerifyingCameras(): ReadonlySet<string> {
  const [verifying, setVerifying] = useState<ReadonlySet<string>>(() => new Set());
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>());

  const set = useCallback((cameraId: string, on: boolean) => {
    const mark = (value: boolean) =>
      setVerifying((current) => {
        if (current.has(cameraId) === value) return current;
        const next = new Set(current);
        if (value) next.add(cameraId);
        else next.delete(cameraId);
        return next;
      });
    const pending = timers.current.get(cameraId);
    if (pending) clearTimeout(pending);
    timers.current.delete(cameraId);
    if (on) {
      timers.current.set(
        cameraId,
        setTimeout(() => {
          timers.current.delete(cameraId);
          mark(false);
        }, VERIFYING_EXPIRES_MS),
      );
    }
    mark(on);
  }, []);

  useRealtimeEvent<VerifyingPayload>(
    CAMERA_VERIFYING,
    useCallback((p: VerifyingPayload) => set(p.camera_id, p.verifying), [set]),
  );

  useEffect(() => {
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
  }, []);

  return verifying;
}
