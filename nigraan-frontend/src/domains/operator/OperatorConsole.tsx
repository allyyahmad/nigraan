import { useCallback, useMemo, useState } from "react";

import { Kbd } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { useIncidentsQuery } from "@/domains/incidents/api";
import { MissedReportDialog } from "@/domains/missed/MissedReportDialog";
import { useZonesQuery } from "@/domains/zones/api";
import { useAppSelector } from "@/store";
import type { DismissalReason, Incident } from "@/types";

import { AlertQueue } from "./AlertQueue";
import { ArrivalDialog, ArrivalStrips } from "./ArrivalAlerts";
import { useArrivals, useQueueKeys } from "./useArrivals";
import { useHeldDismissal } from "./useHeldDismissal";
import { useDemoState } from "./demo";
import { CameraWall, type Layout } from "./CameraWall";
import { DecisionPanel, type Step } from "./DecisionPanel";
import { HeldDismissalStrip } from "./HeldDismissalStrip";
import { SoundToggle } from "./SoundToggle";
import { IN_PROGRESS, NEEDS_DECISION, byQueueOrder } from "./queue";

/**
 * The operator console (F3; FR-M07-01 to -07).
 *
 * The camera wall, the alert queue, and the decision on one screen. An
 * incident arrives as a row the moment the socket says so (built from the
 * event, not a refetch), and by priority: a CRITICAL opens the blocking
 * dialog with its siren until acknowledged, a HIGH raises a banner with its
 * chime, a MEDIUM joins the queue quietly. Sound needs one click after a
 * reload, as browsers require, and the console says so until it has one.
 *
 * Keyboard (FR-M07-07): J and K or the arrows move through the queue, Enter
 * opens, V and D verify and dismiss, 1 to 5 pick a reason, Enter confirms, Esc
 * goes back, F shows the incident's camera full size, G changes the grid.
 */

const LAYOUT_KEY = "nigraan.console.layout";

function storedLayout(): Layout {
  try {
    const n = Number(window.localStorage.getItem(LAYOUT_KEY));
    return n === 2 || n === 3 || n === 4 ? n : 3;
  } catch {
    return 3;
  }
}

export default function OperatorConsole() {
  const role = useAppSelector((s) => s.auth.user?.role);
  const canDecide = role === "OPERATOR" || role === "SECURITY_COMMAND";

  const cameras = useCamerasQuery(undefined, { pollingInterval: 15_000 });
  const zones = useZonesQuery();
  const pending = useIncidentsQuery(NEEDS_DECISION, { pollingInterval: 20_000 });
  const active = useIncidentsQuery(IN_PROGRESS, { pollingInterval: 20_000 });

  const [layout, setLayout] = useState<Layout>(storedLayout);
  const [focused, setFocused] = useState<string | null>(null);
  // D65: a HIGH alert puts its camera full size the moment it arrives, so the
  // operator is looking at the crime, not at a list. Back to the wall is Esc.
  // Only from the wall: when the operator already watches one camera full size,
  // the next HIGH waits in the bar above it instead of switching the picture.
  // DEMO ONLY (scripted demo, DEMO_MODE): the wall stays as it is, so a recording keeps
  // every camera in view; the bar above it says where, and "Open" shows the camera.
  const demo = useDemoState();
  const arrivals = useArrivals(
    demo ? undefined : { onHigh: (incident) => setFocused((now) => now ?? incident.camera_id) },
  );
  const [selected, setSelected] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("idle");
  const [reason, setReason] = useState<DismissalReason | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [missedOpen, setMissedOpen] = useState(false);
  const { held, hold, undo } = useHeldDismissal(setNotice, setNotice);

  const cameraMap = useMemo(() => new Map((cameras.data ?? []).map((c) => [c.camera_id, c])), [cameras.data]);
  const zoneMap = useMemo(() => new Map((zones.data ?? []).map((z) => [z.zone_id, z])), [zones.data]);
  // A dismissal held for its undo window is out of the queue until undone.
  const needsDecision = useMemo(
    () =>
      (pending.data?.items ?? [])
        .filter((i) => i.incident_id !== held?.incident.incident_id)
        .sort(byQueueOrder),
    [pending.data, held],
  );
  const inProgress = useMemo(() => [...(active.data?.items ?? [])].sort(byQueueOrder), [active.data]);
  const queue = useMemo(() => [...needsDecision, ...inProgress], [needsDecision, inProgress]);

  const chooseLayout = useCallback((n: Layout) => {
    setLayout(n);
    try {
      window.localStorage.setItem(LAYOUT_KEY, String(n));
    } catch {
      // Storage unavailable: the choice lasts this visit.
    }
  }, []);

  const open = useCallback((id: string) => {
    setSelected(id);
    setStep("idle");
    setReason(null);
  }, []);
  const close = useCallback(() => setSelected(null), []);

  // The operator's own keys on top of the queue's: F shows the incident's
  // camera full size, G changes the grid, and Esc leaves the full-size view
  // before it closes the incident.
  const extra = useCallback(
    (key: string, incident: Incident | undefined) => {
      if (key === "u" && held) undo();
      else if (key === "g") chooseLayout(layout === 2 ? 3 : layout === 3 ? 4 : 2);
      else if (key === "f" && incident) setFocused(incident.camera_id);
      else return false;
      return true;
    },
    [layout, chooseLayout, held, undo],
  );
  const escape = useCallback(() => {
    if (!focused) return false;
    setFocused(null);
    return true;
  }, [focused]);
  useQueueKeys({ queue, selected, open, close, step, setStep, setReason, canDecide, extra, escape });

  // The camera and where it looks, so a banner says which tile to look at
  // without the operator matching a name against the wall.
  const camName = (i: Incident) => {
    const camera = cameraMap.get(i.camera_id);
    if (!camera) return "an unknown camera";
    return camera.area && camera.area !== camera.name ? `${camera.name} (${camera.area})` : camera.name;
  };

  return (
    <div className="grid h-full min-h-0 grid-cols-[minmax(0,1fr)_400px] font-ui">
      <div className="flex min-h-0 flex-col">
        <ArrivalStrips arrivals={arrivals} where={camName} onOpen={open} />
        {held && <HeldDismissalStrip held={held} onUndo={undo} />}
        {notice && (
          <p role="status" className="border-b border-line bg-panel px-4 py-2 text-label">
            {notice}
          </p>
        )}
        <div className="min-h-0 flex-1">
          <CameraWall
            cameras={cameras.data ?? []}
            open={queue}
            layout={layout}
            onLayout={chooseLayout}
            focused={focused}
            onFocus={setFocused}
            loading={cameras.isLoading}
          />
        </div>
      </div>

      <aside aria-label="Alerts" className="flex min-h-0 flex-col border-l border-line bg-canvas">
        {selected ? (
          <DecisionPanel
            key={selected}
            incidentId={selected}
            cameras={cameraMap}
            canDecide={canDecide}
            step={step}
            onStep={setStep}
            reason={reason}
            onReason={setReason}
            onClose={close}
            onDone={(message, stay) => {
              setNotice(message);
              if (!stay) setSelected(null);
            }}
            onHoldDismissal={(incident, reason, where) => {
              hold(incident, reason, where);
              setSelected(null);
            }}
          />
        ) : (
          <AlertQueue
            needsDecision={needsDecision}
            needsDecisionTotal={pending.data?.total ?? 0}
            inProgress={inProgress}
            inProgressTotal={active.data?.total ?? 0}
            cameras={cameraMap}
            zones={zoneMap}
            selected={selected}
            onSelect={open}
            loading={pending.isLoading}
          />
        )}
        {/* At 1280 px the hint and the two buttons do not fit one line: each keeps
            its words together and the buttons move under the hint. */}
        <div className="flex flex-wrap items-center justify-between gap-x-2 border-t border-line px-3 py-1.5 text-caption text-ink-muted">
          <span className="flex items-center gap-1.5 whitespace-nowrap">
            <Kbd>J</Kbd>
            <Kbd>K</Kbd> move <Kbd>V</Kbd> verify <Kbd>D</Kbd> dismiss <Kbd>G</Kbd> grid
          </span>
          <span className="ml-auto flex items-center gap-1 whitespace-nowrap">
            <button
              type="button"
              onClick={() => setMissedOpen(true)}
              className="rounded-tight px-1.5 py-0.5 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
            >
              Report a missed event
            </button>
            <SoundToggle />
          </span>
        </div>
      </aside>

      {missedOpen && (
        <MissedReportDialog
          open
          onOpenChange={setMissedOpen}
          cameras={cameras.data ?? []}
          initialCamera={focused}
          onReported={setNotice}
        />
      )}
      <ArrivalDialog
        arrivals={arrivals}
        where={camName}
        onOpen={open}
        onRecall={(id) => {
          open(id);
          setStep("recall");
        }}
      />
    </div>
  );
}
