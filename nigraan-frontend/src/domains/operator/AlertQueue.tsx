import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";

import { useNow } from "@/app/time";
import { IncidentRow, StateBlock, cx } from "@/design-system";
import { useIncidentsQuery } from "@/domains/incidents/api";
import type { Camera, Incident, Zone } from "@/types";

/**
 * The alert queue (F3, scene 1; FR-M07-02): what needs the operator's decision,
 * in priority order with its count, then what is decided but still open. One
 * listbox per list; J and K (or the arrows) move through both, Enter opens.
 * Below them, closed until asked for, the day's dismissals, any of which can be
 * reopened with a reason (FR-M06-13).
 */

interface Props {
  needsDecision: Incident[];
  needsDecisionTotal: number;
  inProgress: Incident[];
  inProgressTotal: number;
  cameras: Map<string, Camera>;
  zones: Map<string, Zone>;
  selected: string | null;
  onSelect: (incidentId: string) => void;
  loading: boolean;
}

export function AlertQueue({
  needsDecision,
  needsDecisionTotal,
  inProgress,
  inProgressTotal,
  cameras,
  zones,
  selected,
  onSelect,
  loading,
}: Props) {
  const now = useNow();
  const row = (i: Incident) => (
    <IncidentRow
      key={i.incident_id}
      incident={i}
      cameraName={cameras.get(i.camera_id)?.name ?? "Unknown camera"}
      zoneName={i.zone_id ? zones.get(i.zone_id)?.name : null}
      now={now}
      selected={selected === i.incident_id}
      onSelect={() => onSelect(i.incident_id)}
    />
  );
  return (
    <div className="flex h-full min-h-0 flex-col">
      <List title="Needs a decision" total={needsDecisionTotal} shown={needsDecision.length}>
        {loading && needsDecision.length === 0 ? (
          <StateBlock state="loading" title="Loading the queue" />
        ) : needsDecision.length === 0 ? (
          <p className="px-3 py-6 text-center text-label text-ink-muted">Nothing waits for a decision.</p>
        ) : (
          needsDecision.map(row)
        )}
      </List>
      <List title="In progress" total={inProgressTotal} shown={inProgress.length} grow={false}>
        {inProgress.length === 0 ? (
          <p className="px-3 py-6 text-center text-label text-ink-muted">Nothing is in progress.</p>
        ) : (
          inProgress.map(row)
        )}
      </List>
      <RecentlyDismissed row={row} now={now} />
    </div>
  );
}

const DAY_MS = 24 * 60 * 60 * 1000;

function RecentlyDismissed({ row, now }: { row: (i: Incident) => React.ReactNode; now: Date }) {
  const [open, setOpen] = useState(false);
  const dismissed = useIncidentsQuery(
    { status: ["DISMISSED"], order: "recent", page_size: 30 },
    { skip: !open, pollingInterval: 30_000 },
  );
  // The server keeps the window from the dismissal; this only stops listing
  // what could no longer be reopened.
  const items = (dismissed.data?.items ?? []).filter(
    (i) => now.getTime() - Date.parse(i.updated_at) < DAY_MS,
  );
  return (
    <section aria-label="Dismissed in the last day" className="border-t border-line">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-1.5 bg-panel px-3 py-2 text-left text-caption uppercase tracking-[0.08em] text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
      >
        {open ? (
          <ChevronDown aria-hidden className="size-3.5" />
        ) : (
          <ChevronRight aria-hidden className="size-3.5" />
        )}
        Dismissed in the last day
      </button>
      {open && (
        <div role="listbox" aria-label="Dismissed in the last day" className="max-h-64 overflow-y-auto">
          {dismissed.isLoading ? (
            <StateBlock state="loading" title="Loading dismissals" />
          ) : items.length === 0 ? (
            <p className="px-3 py-4 text-center text-label text-ink-muted">
              Nothing dismissed in the last day.
            </p>
          ) : (
            items.map(row)
          )}
        </div>
      )}
    </section>
  );
}

function List({
  title,
  total,
  shown,
  children,
  grow = true,
}: {
  title: string;
  total: number;
  shown: number;
  children: React.ReactNode;
  /** `false`: as tall as its rows, up to two fifths of the column. An empty
   *  "In progress" took half the column and squeezed the alerts waiting. */
  grow?: boolean;
}) {
  const id = title.toLowerCase().replaceAll(" ", "-");
  return (
    <section
      aria-labelledby={id}
      className={cx(
        "flex min-h-0 flex-col border-b border-line last:border-b-0",
        grow ? "flex-1" : "max-h-[40%] shrink-0",
      )}
    >
      <h2
        id={id}
        className="flex items-center justify-between bg-panel px-3 py-2 text-caption font-semibold uppercase tracking-[0.08em] text-ink-muted"
      >
        {title}
        <span
          className={cx(
            "rounded-full px-2 py-0.5 tabular-nums normal-case tracking-normal",
            total > 0 ? "bg-action/15 text-ink" : "text-ink-muted",
          )}
        >
          {total > shown ? `${shown} of ${total.toLocaleString("en-GB")}` : total}
        </span>
      </h2>
      {/* An empty list is no listbox: ARIA requires one to hold options, and
          the empty state inside it is a sentence, not a choice. */}
      <div
        role={shown > 0 ? "listbox" : undefined}
        aria-labelledby={shown > 0 ? id : undefined}
        className="min-h-0 flex-1 overflow-y-auto"
      >
        {children}
      </div>
    </section>
  );
}
