import { pakistanTime } from "@/app/time";
import { StateBlock } from "@/design-system";
import type { Incident } from "@/types";

import { useIncidentEventsQuery } from "./api";
import { phaseDurations, totalElapsed } from "./responseLog";

/**
 * The response log (F5, scene 1; FR-M06-08, FR-M06-16): where the minutes
 * went, phase by phase, then every recorded step with who took it and what
 * the guard found.
 */

const OUTCOME: Record<string, string> = {
  REAL_INCIDENT: "A real incident",
  NOTHING_FOUND: "Nothing there",
  ALREADY_RESOLVED: "Over before the guard arrived",
};

export function ResponseLog({ incident }: { incident: Incident }) {
  const events = useIncidentEventsQuery(incident.incident_id);
  if (events.isLoading) return <StateBlock state="loading" title="Reading the log" />;
  const rows = [...(events.data ?? [])].sort((a, b) => a.ts.localeCompare(b.ts));
  const phases = phaseDurations(rows);
  const total = totalElapsed(rows);

  return (
    <div className="space-y-5">
      {phases.length > 0 && (
        <dl className="grid grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-label">
          {phases.map((p) => (
            <div key={p.label} className="contents">
              <dt className="text-ink-muted">{p.label}</dt>
              <dd className="font-data tabular-nums">{p.human}</dd>
            </div>
          ))}
          {total && (
            <div className="contents font-medium">
              <dt>{total.label}</dt>
              <dd className="font-data tabular-nums">{total.human}</dd>
            </div>
          )}
        </dl>
      )}
      {incident.guard_outcome && (
        <p className="text-body">
          The guard found:{" "}
          <span className="font-medium">{OUTCOME[incident.guard_outcome] ?? incident.guard_outcome}</span>
        </p>
      )}
      <ol aria-label="Every step" className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
        {rows.map((e) => (
          <li key={e.event_id} className="grid grid-cols-[4.5rem_1fr] gap-3 px-3 py-2 text-label">
            <span className="font-data tabular-nums text-ink-muted">{pakistanTime(new Date(e.ts))}</span>
            <span>
              {e.prev_status ? `${e.prev_status.replaceAll("_", " ").toLowerCase()} to ` : ""}
              <span className="font-medium">{e.new_status.replaceAll("_", " ").toLowerCase()}</span>
              <span className="text-ink-muted"> · {e.actor_role.replaceAll("_", " ").toLowerCase()}</span>
              {e.notes && <span className="block text-ink-muted">{e.notes}</span>}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
