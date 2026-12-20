import { useCallback, useEffect, useRef, useState } from "react";

import { usePreferences } from "@/app/preferences/usePreferences";
import { armSound, playCue, soundArmed } from "@/design-system";
import { incidentsApi } from "@/domains/incidents/api";
import { INCIDENT_CREATED, INCIDENT_ESCALATED, type IncidentEventPayload } from "@/realtime/socket";
import { useRealtimeEvent } from "@/realtime/useRealtime";
import { useAppDispatch } from "@/store";
import type { DismissalReason, Incident } from "@/types";

import type { Step } from "./DecisionPanel";
import { IN_PROGRESS, NEEDS_DECISION, REASONS, incidentFromEvent } from "./queue";

/**
 * How an incident arrives, shared by the operator console and the command
 * console (F3, scenes 2 and 4; FR-M07-02, -03): the row now, from the event
 * itself, then how loud by priority. A CRITICAL opens the blocking dialog with
 * its siren until acknowledged, a HIGH raises a banner with its chime, a MEDIUM
 * joins the queue quietly. Sound needs one interaction after a reload, as
 * browsers require, and the screen says so until it has one.
 *
 * And when nobody answers (FR-M06-04, -04a; F4, scene 2): the server's
 * `incident:escalated` for an alert still awaiting a decision after a minute
 * sounds the siren once and raises a banner; for one nobody dispatched in 90
 * seconds, it says the nearest guard was assigned. One with nobody to assign
 * is the shell's no-guard banner already.
 */

/** How long a HIGH alert's chime repeats unless answered first. */
const HIGH_CHIME_MS = 10_000;

/** The alert card's queue: every HIGH before every MEDIUM, arrival order kept within each. */
export function byUrgency(queue: Incident[]): Incident[] {
  return [...queue.filter((i) => i.priority !== "MEDIUM"), ...queue.filter((i) => i.priority === "MEDIUM")];
}

export type Escalation = { incident: Incident; kind: "unattended" | "auto-assigned" };
export function useArrivals({ onHigh }: { onHigh?: (incident: Incident) => void } = {}) {
  const onHighRef = useRef(onHigh);
  useEffect(() => {
    onHighRef.current = onHigh;
  }, [onHigh]);
  const dispatch = useAppDispatch();
  const { sound } = usePreferences();
  const [critical, setCritical] = useState<Incident | null>(null);
  // HIGH alerts queue rather than replace one another: in the demo three of seven
  // arrived while another was open and were never seen (D71).
  const [highs, setHighs] = useState<Incident[]>([]);
  const high = highs[0] ?? null;
  const [escalation, setEscalation] = useState<Escalation | null>(null);
  const [armed, setArmed] = useState(soundArmed);
  const siren = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (armed) return;
    // On the click, not the press: arming removes the "sounds are off" strip,
    // and removing it on `pointerdown` moved everything below up by a strip's
    // height before the button was released, so the first click after a
    // reload landed on whatever had moved under the pointer (found in F4: an
    // escalation banner's Open did nothing). A window listener hears the click
    // after the button's own handler has run.
    const arm = () => void armSound().then(setArmed);
    window.addEventListener("click", arm, { once: true });
    window.addEventListener("keydown", arm, { once: true });
    return () => {
      window.removeEventListener("click", arm);
      window.removeEventListener("keydown", arm);
    };
  }, [armed]);

  const stopSiren = useCallback(() => {
    siren.current?.();
    siren.current = null;
  }, []);
  useEffect(() => stopSiren, [stopSiren]);

  const onCreated = useCallback(
    (event: IncidentEventPayload) => {
      const incident = incidentFromEvent(event);
      const list = incident.status === "PENDING_VERIFICATION" ? NEEDS_DECISION : IN_PROGRESS;
      dispatch(
        incidentsApi.util.updateQueryData("incidents", list, (draft) => {
          // A MEDIUM raised to HIGH arrives again (D67): the same row, updated.
          const at = draft.items.findIndex((i) => i.incident_id === incident.incident_id);
          if (at >= 0) {
            draft.items[at] = { ...draft.items[at], ...incident };
            return;
          }
          draft.items.unshift(incident);
          draft.total += 1;
        }),
      );
      if (incident.priority === "CRITICAL") {
        setCritical(incident);
        if (sound) {
          stopSiren();
          siren.current = playCue("critical", { loop: true });
        }
      } else if (
        incident.priority === "HIGH" ||
        // An unclassified MEDIUM (Tier-2 could not look in time) stays in the queue only: in the card
        // it sat in front of the named crime that arrived after it.
        (incident.priority === "MEDIUM" && incident.crime_class !== "UNCLASSIFIED")
      ) {
        // MEDIUM gets the card too (one chime, no full-size switch): most real and staged fights score
        // 0.60-0.84 and arrive MEDIUM, and a row appearing silently in the queue went unnoticed.
        // **A HIGH goes ahead of every MEDIUM**, in arrival order within each: in
        // arrival order alone a HIGH waited behind a MEDIUM fight nobody had
        // dismissed yet, its camera not put full size until the MEDIUM was. A
        // MEDIUM raised to HIGH (D67) moves up the same way.
        setHighs((queue) =>
          byUrgency(
            queue.some((i) => i.incident_id === incident.incident_id)
              ? queue.map((i) => (i.incident_id === incident.incident_id ? incident : i))
              : [...queue, incident],
          ),
        );
        // **HIGH's own chime, repeated for at most ten seconds** (FR-M07-03).
        // A single chime went unheard (D65), and the fix had been CRITICAL's
        // siren, which made the two sound the same: the siren now means
        // CRITICAL and nothing else. Stopped by Open or Later, or by itself;
        // CRITICAL's runs until acknowledged.
        if (sound && incident.priority === "MEDIUM") {
          playCue("high");
        } else if (sound) {
          stopSiren();
          siren.current = playCue("high", { loop: true });
          const stop = siren.current;
          window.setTimeout(() => {
            if (siren.current === stop) stopSiren();
          }, HIGH_CHIME_MS);
        }
      }
    },
    [dispatch, sound, stopSiren],
  );
  useRealtimeEvent(INCIDENT_CREATED, onCreated);

  // The camera goes full size for whichever HIGH is in front, as each comes up.
  const front = high?.incident_id;
  useEffect(() => {
    // Full size only for a HIGH; a MEDIUM shows the card and leaves the wall as it is.
    if (high && high.priority === "HIGH") onHighRef.current?.(high);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the front changes
  }, [front]);

  const onEscalated = useCallback(
    (event: IncidentEventPayload) => {
      if (event.unassignable) return;
      const incident = incidentFromEvent(event);
      if (incident.status === "PENDING_VERIFICATION") {
        setEscalation({ incident, kind: "unattended" });
        if (sound) playCue("critical");
      } else if (incident.status === "DISPATCHED") {
        setEscalation({ incident, kind: "auto-assigned" });
      }
    },
    [sound],
  );
  useRealtimeEvent(INCIDENT_ESCALATED, onEscalated);

  return {
    sound,
    armed,
    arm: () => void armSound().then(setArmed),
    high,
    /** HIGH alerts behind the one shown. */
    highsWaiting: Math.max(0, highs.length - 1),
    clearHigh: () => {
      stopSiren();
      setHighs((queue) => queue.slice(1));
    },
    escalation,
    clearEscalation: () => setEscalation(null),
    critical,
    clearCritical: () => {
      stopSiren();
      setCritical(null);
    },
  };
}

export type Arrivals = ReturnType<typeof useArrivals>;

/**
 * The queue's keyboard (FR-M07-07), shared by both consoles: J and K or the
 * arrows move, V and D verify and dismiss, 1 to 5 pick a reason, Enter
 * confirms, Esc goes back. `extra` takes a screen's own keys (the operator's
 * F and G) and says whether it used one. Not while typing in a field or while
 * a dialog is open.
 */
export function useQueueKeys({
  queue,
  selected,
  open,
  close,
  step,
  setStep,
  setReason,
  canDecide,
  extra,
  escape,
}: {
  queue: Incident[];
  selected: string | null;
  open: (incidentId: string) => void;
  close: () => void;
  step: Step;
  setStep: (step: Step) => void;
  setReason: (reason: DismissalReason | null) => void;
  canDecide: boolean;
  extra?: (key: string, incident: Incident | undefined) => boolean;
  /** A screen's own Esc before the queue's, such as leaving a full-size camera. */
  escape?: () => boolean;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [role=dialog], [role=alertdialog]")) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const key = e.key.toLowerCase();
      const at = queue.findIndex((i) => i.incident_id === selected);
      const incident = at >= 0 ? queue[at] : undefined;
      if (key === "j" || key === "arrowdown") {
        const next = queue[Math.min(at + 1, queue.length - 1)];
        if (next) open(next.incident_id);
      } else if (key === "k" || key === "arrowup") {
        const prev = queue[Math.max(at - 1, 0)];
        if (prev) open(prev.incident_id);
      } else if (key === "escape") {
        if (step !== "idle") {
          setStep("idle");
          setReason(null);
        } else if (!escape?.()) close();
      } else if (selected && canDecide && step === "idle" && key === "v") {
        if (incident?.status === "PENDING_VERIFICATION") setStep("verify");
      } else if (selected && canDecide && step === "idle" && key === "d") {
        if (incident?.status === "PENDING_VERIFICATION") setStep("dismiss");
      } else if ((step === "dismiss" || step === "recall") && /^[1-5]$/.test(key)) {
        setReason(REASONS[Number(key) - 1].value);
      } else if (key === "enter" && step !== "idle") {
        // The panel's confirm button is the one place a decision is made.
        document.querySelector<HTMLButtonElement>("[aria-label=Decision] button[data-confirm]")?.click();
      } else if (!extra?.(key, incident)) {
        return;
      }
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [queue, selected, open, close, step, setStep, setReason, canDecide, extra, escape]);
}
