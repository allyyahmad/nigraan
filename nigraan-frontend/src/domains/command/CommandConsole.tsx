import { useCallback, useMemo, useState } from "react";

import { Kbd } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { useGuardsOnDutyQuery } from "@/domains/guards/api";
import { useIncidentsQuery, useLazyIncidentsQuery, useOpenByCameraQuery } from "@/domains/incidents/api";
import { AlertQueue } from "@/domains/operator/AlertQueue";
import { ArrivalDialog, ArrivalStrips } from "@/domains/operator/ArrivalAlerts";
import { DecisionPanel, type Step } from "@/domains/operator/DecisionPanel";
import { HeldDismissalStrip } from "@/domains/operator/HeldDismissalStrip";
import { SoundToggle } from "@/domains/operator/SoundToggle";
import { useArrivals, useQueueKeys } from "@/domains/operator/useArrivals";
import { useHeldDismissal } from "@/domains/operator/useHeldDismissal";
import { IN_PROGRESS, NEEDS_DECISION, byQueueOrder } from "@/domains/operator/queue";
import { HeatCircles } from "@/domains/analytics/HeatCircles";
import { useHeatmapQuery } from "@/domains/analytics/api";
import { IncidentSearch } from "@/domains/incidents/IncidentSearch";
import { MissedReportDialog } from "@/domains/missed/MissedReportDialog";
import { useZonesQuery } from "@/domains/zones/api";
import { useAppSelector } from "@/store";
import type { DismissalReason, Incident } from "@/types";

import { EstateMap } from "./EstateMap";
import { LEGEND } from "./markers";

/**
 * The command console (F3, scene 4; FR-M08-01 to -04): the estate map beside
 * the same queue and decision panel the operator uses, so a verified incident
 * is dispatched here the same way, with the nearest guard on duty already
 * chosen. A pin is a camera with open incidents; choosing one opens its most
 * urgent, and choosing an incident in the queue moves the map to its camera.
 *
 * **Counts come from the server**, not from what the page loaded (F1's
 * sign-off found the legacy map saying "0 live incidents" beside a shell
 * counting 1,892). Each pin counts every open incident at its camera
 * (`GET /incidents/by-camera`), and choosing it asks the server for that
 * camera's most urgent, which may be on no page the queue has loaded.
 *
 * Guards' positions refresh every 30 seconds, as FR-M08-02 asks and the guard
 * app pings; incidents arrive and change by socket, with polling as a floor.
 */

const GUARD_REFRESH_MS = 30_000;

export default function CommandConsole() {
  const role = useAppSelector((s) => s.auth.user?.role);
  const canDecide = role === "OPERATOR" || role === "SECURITY_COMMAND";
  const arrivals = useArrivals();

  const cameras = useCamerasQuery(undefined, { pollingInterval: 15_000 });
  const zones = useZonesQuery();
  const guards = useGuardsOnDutyQuery(undefined, { pollingInterval: GUARD_REFRESH_MS });
  const pending = useIncidentsQuery(NEEDS_DECISION, { pollingInterval: 20_000 });
  const active = useIncidentsQuery(IN_PROGRESS, { pollingInterval: 20_000 });
  const counts = useOpenByCameraQuery(undefined, { pollingInterval: 20_000 });

  const [selected, setSelected] = useState<string | null>(null);
  const [mapCamera, setMapCamera] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("idle");
  const [reason, setReason] = useState<DismissalReason | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [missedOpen, setMissedOpen] = useState(false);
  // FR-M08-07: the last 30 days' verified incidents over the map, on request.
  const [showHeat, setShowHeat] = useState(false);
  const heat = useHeatmapQuery({ days: 30 }, { skip: !showHeat });
  const { held, hold, undo } = useHeldDismissal(setNotice, setNotice);

  const cameraMap = useMemo(() => new Map((cameras.data ?? []).map((c) => [c.camera_id, c])), [cameras.data]);
  const zoneMap = useMemo(() => new Map((zones.data ?? []).map((z) => [z.zone_id, z])), [zones.data]);
  const needsDecision = useMemo(
    () =>
      (pending.data?.items ?? [])
        .filter((i) => i.incident_id !== held?.incident.incident_id)
        .sort(byQueueOrder),
    [pending.data, held],
  );
  const inProgress = useMemo(() => [...(active.data?.items ?? [])].sort(byQueueOrder), [active.data]);
  const queue = useMemo(() => [...needsDecision, ...inProgress], [needsDecision, inProgress]);

  const pendingTotal = pending.data?.total ?? 0;
  const activeTotal = active.data?.total ?? 0;
  const onDuty = guards.data ?? [];

  const open = useCallback(
    (id: string) => {
      setSelected(id);
      setStep("idle");
      setReason(null);
      const incident = queue.find((i) => i.incident_id === id);
      if (incident) setMapCamera(incident.camera_id);
    },
    [queue],
  );
  const close = useCallback(() => setSelected(null), []);
  const extra = useCallback(
    (key: string) => {
      if (key !== "u" || !held) return false;
      undo();
      return true;
    },
    [held, undo],
  );
  useQueueKeys({ queue, selected, open, close, step, setStep, setReason, canDecide, extra });

  // A pin opens its camera's most urgent open incident; a plain camera just centres.
  const [mostUrgent] = useLazyIncidentsQuery();
  const onCamera = async (cameraId: string) => {
    setMapCamera(cameraId);
    const top = await mostUrgent({ camera_id: cameraId, open: true, order: "priority", page_size: 1 })
      .unwrap()
      .catch(() => null);
    const first = top?.items[0];
    if (first) {
      setSelected(first.incident_id);
      setStep("idle");
      setReason(null);
    }
  };

  const camName = (i: Incident) => cameraMap.get(i.camera_id)?.name ?? "an unknown camera";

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
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line px-4 py-2">
          <p className="text-label">
            <span className="font-semibold tabular-nums">{pendingTotal.toLocaleString("en-GB")}</span>{" "}
            awaiting a decision ·{" "}
            <span className="font-semibold tabular-nums">{activeTotal.toLocaleString("en-GB")}</span> in
            progress · <span className="font-semibold tabular-nums">{onDuty.length}</span>{" "}
            {onDuty.length === 1 ? "guard" : "guards"} on duty
          </p>
          <div className="flex items-center gap-2">
            <IncidentSearch cameras={cameraMap} />
            <button
              type="button"
              aria-pressed={showHeat}
              onClick={() => setShowHeat((on) => !on)}
              className={`rounded-soft px-2.5 py-1.5 text-label ring-1 ring-inset focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus ${showHeat ? "bg-action/15 font-medium text-ink ring-action" : "ring-line-strong hover:bg-line/40"}`}
            >
              Heatmap, 30 days
            </button>
          </div>
          <ul aria-label="Map key" className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {LEGEND.map((entry) => (
              <li key={entry.status} className="flex items-center gap-1.5 text-caption text-ink-muted">
                <span
                  aria-hidden
                  className={`grid size-4 place-items-center rounded-full text-[9px] font-bold ${entry.tone}`}
                >
                  {entry.glyph}
                </span>
                {entry.label}
              </li>
            ))}
            <li className="flex items-center gap-1.5 text-caption text-ink-muted">
              <span
                aria-hidden
                className="grid size-4 place-items-center rounded-full bg-cam-healthy text-[8px] font-semibold text-canvas"
              >
                G
              </span>
              Guard
            </li>
          </ul>
        </div>
        <div className="relative isolate min-h-0 flex-1">
          <EstateMap
            cameras={cameras.data ?? []}
            counts={counts.data ?? []}
            guards={onDuty}
            zones={zones.data ?? []}
            selectedCamera={mapCamera}
            onCamera={onCamera}
            overlay={showHeat && heat.data ? <HeatCircles points={heat.data.points} /> : null}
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
            needsDecisionTotal={pendingTotal}
            inProgress={inProgress}
            inProgressTotal={activeTotal}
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
            <Kbd>K</Kbd> move <Kbd>V</Kbd> verify <Kbd>D</Kbd> dismiss <Kbd>Esc</Kbd> back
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
          initialCamera={mapCamera}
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
