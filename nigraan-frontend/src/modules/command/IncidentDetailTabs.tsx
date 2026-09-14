import { useState } from "react";
import { Clock, Film, Footprints, ShieldAlert } from "lucide-react";

import { useEvidenceQuery } from "@/store/api/evidenceApi";
import { useIncidentEventsQuery } from "@/store/api/incidentsApi";
import type { Incident } from "@/types";
import { phaseDurations } from "./responseLog";

/**
 * Per-incident detail — FR-M08-05, task 4.8.
 *
 * The requirement names three tabs: **Evidence** (clip + keyframes), **Suspect
 * Trail** (timeline + map polyline) and **Response Log** (event timestamps +
 * phase durations).
 *
 * **Two of the three have data. The third says so.** The suspect trail needs
 * Re-ID sightings from M04, which is task **5.10** — there is no `persons`
 * table, no `person_sightings`, and no endpoint. Drawing a plausible polyline
 * from incident timestamps would produce a moving dot that looks like a tracked
 * person and is an invention; this project has already paid once for a surface
 * that showed numbers nothing measured. So the tab exists, is honest about
 * being empty, and names what fills it.
 */

interface Props {
  incident: Incident;
}

type TabId = "evidence" | "trail" | "response";

const TABS: { id: TabId; label: string; icon: typeof Film }[] = [
  { id: "evidence", label: "Evidence", icon: Film },
  { id: "trail", label: "Suspect Trail", icon: Footprints },
  { id: "response", label: "Response Log", icon: Clock },
];

export function IncidentDetailTabs({ incident }: Props) {
  const [tab, setTab] = useState<TabId>("evidence");

  return (
    <div className="space-y-3">
      <div role="tablist" aria-label="Incident detail" className="flex gap-1 border-b border-border">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`flex items-center gap-1.5 border-b-2 px-2.5 py-1.5 text-[12px] transition-colors ${
              tab === id
                ? "border-primary text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      <div role="tabpanel">
        {tab === "evidence" && <EvidenceTab incident={incident} />}
        {tab === "trail" && <TrailTab />}
        {tab === "response" && <ResponseTab incident={incident} />}
      </div>
    </div>
  );
}

function EvidenceTab({ incident }: Props) {
  const { data, isLoading, isError } = useEvidenceQuery(incident.incident_id);

  if (isLoading) return <Muted>Loading evidence…</Muted>;
  // A 404 is the normal answer for the first half-minute of an incident's life:
  // FR-M05-01b defers the cut by a post-roll.
  if (isError || !data) return <Muted>No evidence has been cut for this incident yet.</Muted>;

  if (!data.is_blurred) {
    return (
      <div className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning/10 p-3">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
        <div className="text-[12px]">
          <div className="font-medium">Nothing to show</div>
          <p className="mt-0.5 text-muted-foreground">
            This clip was never blurred, so there is no copy that may be displayed. The original is retained
            and reachable only through an audited unmask.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {data.clip_url && (
        <video
          src={data.clip_url}
          controls
          preload="metadata"
          className="w-full rounded-md border border-border bg-black"
        />
      )}
      {(data.keyframe_urls ?? []).length > 0 && (
        <div className="grid grid-cols-3 gap-1.5">
          {(data.keyframe_urls ?? []).map((url, i) => (
            <img
              key={url}
              src={url}
              // FR-M05-02's three stills are approach, act and aftermath — in
              // that order, which is what makes them a story rather than three
              // pictures.
              alt={["Approach", "At onset", "Aftermath"][i] ?? `Keyframe ${i + 1}`}
              className="w-full rounded border border-border"
            />
          ))}
        </div>
      )}
      {data.is_partial && (
        <p className="text-[11px] text-warning">
          Partial — the buffer could not supply the whole window. Do not read this as the complete event.
        </p>
      )}
    </div>
  );
}

function TrailTab() {
  return (
    <div className="rounded-md border border-dashed border-border p-4">
      <p className="text-[12.5px] font-medium">No suspect trail yet</p>
      <p className="mt-1 text-[11.5px] leading-snug text-muted-foreground">
        A trail is built from Re-ID sightings across cameras (FR-M04-02), which arrives with task 5.10.
        Nothing is drawn here until then — a polyline inferred from incident timestamps would look like a
        tracked person and would be an invention.
      </p>
    </div>
  );
}

function ResponseTab({ incident }: Props) {
  const { data: events = [], isLoading } = useIncidentEventsQuery(incident.incident_id);

  if (isLoading) return <Muted>Loading the response log…</Muted>;
  if (events.length === 0) return <Muted>No events recorded.</Muted>;

  const phases = phaseDurations(events);

  return (
    <div className="space-y-3">
      <ol className="space-y-1.5">
        {events.map((event) => (
          <li key={event.event_id} className="flex gap-2 text-[12px]">
            <time dateTime={event.ts} className="shrink-0 font-mono text-[11px] text-muted-foreground">
              {new Date(event.ts).toLocaleTimeString()}
            </time>
            <span>
              <span className="font-medium">{event.event_type}</span>
              {event.prev_status && event.new_status && (
                <span className="text-muted-foreground">
                  {" "}
                  · {event.prev_status} → {event.new_status}
                </span>
              )}
              {event.actor_role && <span className="text-muted-foreground"> · {event.actor_role}</span>}
            </span>
          </li>
        ))}
      </ol>

      {phases.length > 0 && (
        <div className="rounded-md border border-border bg-muted/30 p-2.5">
          <h3 className="text-[11.5px] font-medium">Phase durations</h3>
          <dl className="mt-1 space-y-0.5">
            {phases.map((phase) => (
              <div key={phase.label} className="flex justify-between text-[11.5px]">
                <dt className="text-muted-foreground">{phase.label}</dt>
                <dd className="font-mono">{phase.human}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}

function Muted({ children }: { children: React.ReactNode }) {
  return <p className="text-[12.5px] text-muted-foreground">{children}</p>;
}
