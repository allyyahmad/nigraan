import { pakistanDateTime, pakistanTime } from "@/app/time";
import { CLASS_LABEL, SEVERITY } from "@/design-system";
import { useEvidenceQuery } from "@/domains/evidence/api";
import { useAppSelector } from "@/store";
import type { Camera, IncidentDetail } from "@/types";

import { useIncidentEventsQuery } from "./api";
import { phaseDurations, totalElapsed } from "./responseLog";

/**
 * The incident report on A4 (F5, scene 6; FR-M08-06): summary, keyframes,
 * the response timeline and the system's metadata, through the browser's own
 * print, which FR-M08-06 asks for instead of a server-side renderer on an edge
 * box already busy with the pipeline. Hidden on screen; the page prints it
 * alone, in dark ink on white whatever the console's theme.
 *
 * **Only the blurred stills.** The unblurred original never reaches paper,
 * which is the point of an audited unmask. The suspect trail is left out, and
 * the report says why, rather than an empty heading a reader would take for
 * "nobody was seen".
 */

function raisedBy(i: IncidentDetail): string {
  switch (i.source) {
    case "MODEL":
      return `The camera's model, ${Math.round(i.confidence * 100)}% confident`;
    case "ZONE_RULE":
      return "A restricted-zone rule";
    case "PANIC":
      return "A guard's panic button";
    default:
      return "The system";
  }
}

const OUTCOME: Record<string, string> = {
  REAL_INCIDENT: "A real incident",
  NOTHING_FOUND: "Nothing there",
  ALREADY_RESOLVED: "Over before the guard arrived",
};

export function IncidentReport({ incident: i, camera }: { incident: IncidentDetail; camera?: Camera }) {
  const evidence = useEvidenceQuery(i.incident_id);
  const events = useIncidentEventsQuery(i.incident_id);
  const user = useAppSelector((s) => s.auth.user);
  const rows = [...(events.data ?? [])].sort((a, b) => a.ts.localeCompare(b.ts));
  const phases = phaseDurations(rows);
  const total = totalElapsed(rows);
  const stills = (evidence.data?.is_blurred ? (evidence.data.keyframe_urls ?? []) : []).slice(0, 3);

  const facts: [string, string][] = [
    ["What", CLASS_LABEL[i.crime_class]],
    ["Where", [camera?.name, camera?.area].filter(Boolean).join(", ") || "An unknown camera"],
    ["When", pakistanDateTime(new Date(i.detection_time))],
    ["Priority", SEVERITY[i.priority].label],
    ["Raised by", raisedBy(i)],
    ["Status", i.status.replaceAll("_", " ").toLowerCase()],
  ];
  if (i.guard_outcome) facts.push(["The guard found", OUTCOME[i.guard_outcome] ?? i.guard_outcome]);

  return (
    <article data-theme="light" className="hidden bg-raised font-ui text-ink print:block">
      <header className="flex items-baseline justify-between border-b-2 border-ink pb-2">
        <h1 className="text-[20pt] font-semibold">Incident report</h1>
        <p className="font-data text-[9pt]">Nigraan · {i.incident_id}</p>
      </header>

      <h2 className="mt-5 text-[12pt] font-semibold">Summary</h2>
      <dl className="mt-1 grid grid-cols-[9rem_1fr] gap-y-1 text-[10pt]">
        {facts.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-muted">{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>

      <h2 className="mt-5 text-[12pt] font-semibold">Keyframes</h2>
      {stills.length > 0 ? (
        <div className="mt-1 grid grid-cols-3 gap-2">
          {stills.map((src, n) => (
            <img key={src} src={src} alt={`Keyframe ${n + 1}`} className="w-full border border-line" />
          ))}
        </div>
      ) : (
        <p className="mt-1 text-[10pt] text-ink-muted">No blurred keyframes were kept for this incident.</p>
      )}
      <p className="mt-1 text-[8pt] text-ink-muted">
        Faces are blurred. The unblurred original is never printed.
      </p>

      <h2 className="mt-5 text-[12pt] font-semibold">Suspect trail</h2>
      <p className="mt-1 text-[10pt] text-ink-muted">
        Not included: following a person across cameras needs the re-identification model, which is not
        installed yet.
      </p>

      <h2 className="mt-5 text-[12pt] font-semibold">Response</h2>
      {phases.length > 0 && (
        <dl className="mt-1 grid grid-cols-[14rem_auto] gap-y-0.5 text-[10pt]">
          {phases.map((p) => (
            <div key={p.label} className="contents">
              <dt className="text-ink-muted">{p.label}</dt>
              <dd className="font-data">{p.human}</dd>
            </div>
          ))}
          {total && (
            <div className="contents font-semibold">
              <dt>{total.label}</dt>
              <dd className="font-data">{total.human}</dd>
            </div>
          )}
        </dl>
      )}
      <table className="mt-2 w-full border-collapse text-[9pt]">
        <thead>
          <tr className="border-b border-ink text-left">
            <th className="py-1 pr-2 font-semibold">Time</th>
            <th className="py-1 pr-2 font-semibold">Step</th>
            <th className="py-1 pr-2 font-semibold">By</th>
            <th className="py-1 font-semibold">Note</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <tr key={e.event_id} className="border-b border-line align-top">
              <td className="py-1 pr-2 font-data">{pakistanTime(new Date(e.ts))}</td>
              <td className="py-1 pr-2">{e.new_status.replaceAll("_", " ").toLowerCase()}</td>
              <td className="py-1 pr-2">{e.actor_role.replaceAll("_", " ").toLowerCase()}</td>
              <td className="py-1">{e.notes ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <section className="break-inside-avoid">
        <h2 className="mt-5 text-[12pt] font-semibold">System</h2>
        <dl className="mt-1 grid grid-cols-[9rem_1fr] gap-y-0.5 text-[9pt]">
          <dt className="text-ink-muted">Incident</dt>
          <dd className="font-data">{i.incident_id}</dd>
          <dt className="text-ink-muted">Trace</dt>
          <dd className="font-data">{i.correlation_id ?? "none recorded"}</dd>
          <dt className="text-ink-muted">Raised</dt>
          <dd>{pakistanDateTime(new Date(i.created_at))}</dd>
          <dt className="text-ink-muted">Printed</dt>
          <dd>
            {pakistanDateTime(new Date())} by {user?.full_name ?? "unknown"}
          </dd>
        </dl>
      </section>
    </article>
  );
}
