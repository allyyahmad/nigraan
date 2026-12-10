import { pakistanTime } from "@/app/time";
import { StateBlock, cx } from "@/design-system";
import type { Incident } from "@/types";

import { useIncidentEventsQuery } from "./api";
import { actorWords, stepWords } from "./responseLog";

/**
 * The response log (F5, scene 1; FR-M06-08, FR-M06-16): every recorded step,
 * in words, with when and who. Where the minutes went, phase by phase, is in
 * the summary beside it (`IncidentSummary`).
 */
export function ResponseLog({ incident }: { incident: Incident }) {
  const events = useIncidentEventsQuery(incident.incident_id);
  if (events.isLoading) return <StateBlock state="loading" title="Reading the log" />;
  const rows = [...(events.data ?? [])].sort((a, b) => a.ts.localeCompare(b.ts));
  if (rows.length === 0) return <StateBlock state="empty" title="Nothing has been recorded yet" />;

  return (
    <ol aria-label="Every step" className="relative space-y-0">
      {rows.map((e, n) => {
        const last = n === rows.length - 1;
        return (
          <li
            key={e.event_id}
            className="relative grid grid-cols-[4.75rem_1.5rem_1fr] gap-x-2 pb-5 last:pb-0"
          >
            <span className="pt-0.5 text-label tabular-nums text-ink-muted">
              {pakistanTime(new Date(e.ts))}
            </span>
            <span aria-hidden className="relative flex justify-center">
              {!last && <span className="absolute bottom-[-1.25rem] top-4 w-px bg-line" />}
              <span
                className={cx(
                  "relative mt-1 size-3 rounded-full ring-2",
                  last ? "bg-action ring-action/30" : "bg-panel ring-line-strong",
                )}
              />
            </span>
            <span className="min-w-0">
              <span className="block text-body font-medium">{stepWords(e)}</span>
              <span className="block text-label text-ink-muted">by {actorWords(e)}</span>
              {e.notes && <span className="mt-1 block text-label text-ink-muted">{e.notes}</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
