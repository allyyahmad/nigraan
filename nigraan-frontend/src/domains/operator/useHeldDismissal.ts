import { useCallback, useEffect, useRef, useState } from "react";

import { CLASS_LABEL } from "@/design-system";
import { useTransitionMutation } from "@/domains/incidents/api";
import { refusal } from "@/store/refusal";
import type { DismissalReason, Incident } from "@/types";

/**
 * The ten-second undo on a dismissal (FR-M07-07; F4, scene 1).
 *
 * **The dismissal is held here and sent when the ten seconds are up**, not sent
 * and then taken back. FR-M07-07 exists because a dismissal becomes a label in
 * the retraining set; an undone one should never have been written, not be
 * written and then reversed. Closing the page inside the window leaves the
 * incident awaiting a decision, which is the safe way to fail. Dismissing a
 * second incident while one is held sends the first at once.
 */

export const UNDO_SECONDS = 10;

export interface Held {
  incident: Incident;
  reason: DismissalReason;
  where: string;
  until: number;
}

export function useHeldDismissal(onSent: (message: string) => void, onFailed: (message: string) => void) {
  const [transition] = useTransitionMutation();
  const [held, setHeld] = useState<Held | null>(null);
  const heldRef = useRef<Held | null>(null);
  useEffect(() => {
    heldRef.current = held;
  }, [held]);

  const send = useCallback(
    async (h: Held) => {
      try {
        await transition({
          id: h.incident.incident_id,
          body: { to: "DISMISSED", reason: h.reason, client_action_id: crypto.randomUUID() },
        }).unwrap();
        onSent(`Dismissed: ${CLASS_LABEL[h.incident.crime_class]} at ${h.where}.`);
      } catch (err) {
        onFailed(refusal(err, "The dismissal did not go through; the incident still awaits a decision."));
      }
    },
    [transition, onSent, onFailed],
  );

  const hold = useCallback(
    (incident: Incident, reason: DismissalReason, where: string) => {
      const previous = heldRef.current;
      if (previous) void send(previous);
      setHeld({ incident, reason, where, until: Date.now() + UNDO_SECONDS * 1000 });
    },
    [send],
  );

  const undo = useCallback(() => setHeld(null), []);

  // Sent when the window closes.
  useEffect(() => {
    if (!held) return;
    const timer = setTimeout(
      () => {
        setHeld(null);
        void send(held);
      },
      Math.max(0, held.until - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [held, send]);

  // Leaving the console inside the window means it: send rather than drop.
  useEffect(
    () => () => {
      if (heldRef.current) void send(heldRef.current);
    },
    // Only on unmount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  return { held, hold, undo };
}
