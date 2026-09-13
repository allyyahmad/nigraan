import { useMemo, useState } from "react";
import { toast } from "sonner";

import { CommandMap } from "@/modules/command/CommandMap";
import { DispatchPanel } from "@/modules/command/DispatchPanel";
import { IncidentDetailTabs } from "@/modules/command/IncidentDetailTabs";
import { IncidentReport } from "@/modules/command/IncidentReport";
import { LEGEND } from "@/modules/command/markers";
import { useCamerasQuery } from "@/store/api/camerasApi";
import { useGuardsOnDutyQuery } from "@/store/api/guardsApi";
import { useIncidentsQuery, useTransitionMutation } from "@/store/api/incidentsApi";
import { useZonesQuery } from "@/store/api/zonesApi";
import type { Incident } from "@/types";

/**
 * The command dashboard — M08, task 4.8.
 *
 * **Guard badges refresh every 30 seconds because FR-M08-02 says so**, and
 * because that is the rate the guard app pings at: faster re-reads the same
 * row, slower draws a dot that has moved.
 *
 * Incidents refresh faster. They arrive by Socket.IO on the operator surface,
 * but this page is a map rather than a queue and a missed pin is a place nobody
 * is watching, so it also polls as a floor under the socket.
 */

/** FR-M08-02, in milliseconds. */
const GUARD_REFRESH_MS = 30_000;
const INCIDENT_REFRESH_MS = 10_000;

/** What the map is for: incidents somebody still has to act on. */
const LIVE_STATUSES = new Set(["PENDING_VERIFICATION", "VERIFIED", "DISPATCHED", "ACKNOWLEDGED", "ON_SCENE"]);

export default function CommandPage() {
  const { data: cameras = [] } = useCamerasQuery();
  const { data: zones = [] } = useZonesQuery();
  const { data: guards = [] } = useGuardsOnDutyQuery(undefined, {
    pollingInterval: GUARD_REFRESH_MS,
  });
  const { data: incidentPage } = useIncidentsQuery(
    { page_size: 100 },
    { pollingInterval: INCIDENT_REFRESH_MS },
  );
  const [transition, { isLoading: dispatching }] = useTransitionMutation();
  const [selected, setSelected] = useState<Incident | null>(null);

  const live = useMemo(
    () => (incidentPage?.items ?? []).filter((i) => LIVE_STATUSES.has(i.status)),
    [incidentPage],
  );

  // Which cameras own an armed zone. See `markers.ts`: this is the honest
  // stand-in for FR-M08-01's zone polygons, which are frame-space and cannot be
  // drawn on the earth (drift item D55).
  const armedCameraIds = useMemo(
    () => new Set(zones.filter((z) => z.is_active && z.camera_id).map((z) => z.camera_id as string)),
    [zones],
  );

  const dispatch = async (guardId: string) => {
    if (!selected) return;
    try {
      await transition({
        id: selected.incident_id,
        body: {
          to: "DISPATCHED",
          guard_id: guardId,
          client_action_id: crypto.randomUUID(),
        },
      }).unwrap();
      toast.success("Guard dispatched");
      setSelected(null);
    } catch {
      // Nothing was flipped locally, so there is nothing to roll back.
      toast.error("Could not dispatch", {
        description: "The server refused the transition. The map is unchanged.",
      });
    }
  };

  return (
    <div className="flex h-full flex-col gap-3 p-3">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-[15px] font-semibold">Command</h1>
          <p className="text-[12px] text-muted-foreground">
            {live.length} live {live.length === 1 ? "incident" : "incidents"} · {guards.length} on duty ·{" "}
            {cameras.length} cameras
          </p>
        </div>

        <ul className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {LEGEND.map((entry) => (
            <li key={entry.status} className="flex items-center gap-1 text-[11px]">
              <span
                aria-hidden
                className="flex h-4 w-4 items-center justify-center rounded-full text-[9px] font-bold text-white"
                style={{ background: entry.colour }}
              >
                {entry.glyph}
              </span>
              <span className="text-muted-foreground">{entry.label}</span>
            </li>
          ))}
        </ul>
      </header>

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[1fr_320px]">
        <div className="min-h-[420px] overflow-hidden rounded-md border border-border">
          <CommandMap
            cameras={cameras}
            incidents={live}
            guards={guards}
            armedCameraIds={armedCameraIds}
            selectedIncidentId={selected?.incident_id}
            onSelectIncident={setSelected}
          />
        </div>

        <aside className="overflow-y-auto rounded-md border border-border bg-card p-3">
          {selected === null ? (
            <p className="text-[12.5px] text-muted-foreground">Select an incident pin to dispatch a guard.</p>
          ) : (
            <div className="space-y-3">
              <div>
                <h2 className="text-[14px] font-semibold">{selected.crime_class}</h2>
                <p className="text-[12px] text-muted-foreground">
                  {selected.status} ·{" "}
                  {cameras.find((c) => c.camera_id === selected.camera_id)?.name ?? "unknown camera"}
                </p>
              </div>

              {selected.status === "VERIFIED" || selected.status === "PENDING_VERIFICATION" ? (
                <DispatchPanel
                  // Fresh state per incident — see `DispatchPanel`. **Prefixed,
                  // because the detail tabs below remount on the same id**: two
                  // siblings carrying the same key is a React collision, and
                  // the browser console said so the first time both were on the
                  // page together.
                  key={`dispatch-${selected.incident_id}`}
                  incident={selected}
                  onDispatch={dispatch}
                  pending={dispatching}
                />
              ) : (
                <p className="text-[12.5px] text-muted-foreground">
                  Already dispatched — no further assignment from here.
                </p>
              )}

              {/* FR-M08-05 and FR-M08-06. Keyed so a different incident gets
                  fresh tab state rather than inheriting the last one's. */}
              <IncidentDetailTabs key={`detail-${selected.incident_id}`} incident={selected} />
              <IncidentReport
                incident={selected}
                camera={cameras.find((c) => c.camera_id === selected.camera_id)}
              />
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
