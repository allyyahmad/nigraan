import { Printer } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useEvidenceQuery } from "@/domains/evidence/api";
import { useIncidentEventsQuery } from "@/domains/incidents/api";
import type { Camera, Incident } from "@/types";
import { phaseDurations, totalElapsed } from "./responseLog";

/**
 * The downloadable incident report — FR-M08-06, task 4.8.
 *
 * **Rendered through a print stylesheet and the browser's print-to-PDF, which
 * the requirement specifies and which is the right call anyway.** A server-side
 * PDF renderer means a headless browser in the deployment image — Chromium and
 * its font stack, on an edge box already measured at 4.25 cores for the
 * pipeline alone (D40) — to lay out a page this machine can already lay out.
 * FR-M08-06 says "a serverless mechanism" for that reason, and FR-M09-04 reuses
 * it.
 *
 * **What it must not do is claim more than it has.** The suspect trail is a
 * section this report does not carry, because Re-ID sightings arrive at task
 * 5.10; saying so in the document is better than an empty heading a reader
 * takes for "no suspects seen". Evidence stills are the blurred copies —
 * FR-M05-04a's original never reaches a page that can be printed and passed
 * around, which is the whole point of an audited unmask.
 */

interface Props {
  incident: Incident;
  camera?: Camera;
}

export function IncidentReport({ incident, camera }: Props) {
  const { data: evidence } = useEvidenceQuery(incident.incident_id);
  const { data: events = [] } = useIncidentEventsQuery(incident.incident_id);
  const phases = phaseDurations(events);
  const total = totalElapsed(events);

  return (
    <>
      <Button
        size="sm"
        variant="outline"
        className="w-full gap-1.5 print:hidden"
        onClick={() => window.print()}
      >
        <Printer className="h-3.5 w-3.5" /> Print / save as PDF
      </Button>

      {/* Hidden on screen, laid out for paper. Kept in the DOM rather than
          opened in a new window so the printed page uses the same data the
          operator is looking at — a second fetch could disagree with it. */}
      {/* `data-theme="light"` re-scopes the tokens for this subtree, so paper
          gets dark ink whichever theme the console was in when printed. */}
      <article data-theme="light" className="hidden text-ink print:block">
        <header className="mb-4 border-b border-ink pb-2">
          <h1 className="text-lg font-bold">Incident report</h1>
          <p className="text-xs">Nigraan · {incident.incident_id}</p>
        </header>

        <section className="mb-4">
          <h2 className="mb-1 text-sm font-semibold">Summary</h2>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-0.5 text-xs">
            <Row label="Class" value={incident.crime_class} />
            <Row label="Priority" value={incident.priority} />
            <Row label="Status" value={incident.status} />
            <Row label="Source" value={incident.source} />
            <Row label="Camera" value={camera?.name ?? incident.camera_id} />
            <Row label="Detected" value={new Date(incident.detection_time).toLocaleString()} />
            {/* Confidence is meaningless for three of the four sources — a zone
                rule and a panic press have no model behind them — so it is
                printed only where it means something. */}
            {incident.source === "MODEL" && (
              <Row label="Confidence" value={`${Math.round(incident.confidence * 100)}%`} />
            )}
          </dl>
        </section>

        {evidence?.is_blurred && (evidence.keyframe_urls ?? []).length > 0 && (
          <section className="mb-4">
            <h2 className="mb-1 text-sm font-semibold">Keyframes</h2>
            <p className="mb-1 text-[10px]">
              Faces are blurred. The unblurred original is retained separately and released only through an
              audited request.
            </p>
            <div className="flex gap-2">
              {(evidence.keyframe_urls ?? []).map((url, i) => (
                <figure key={url} className="w-1/3">
                  <img src={url} alt="" className="w-full border border-ink" />
                  <figcaption className="text-[10px]">
                    {["Approach", "At onset", "Aftermath"][i] ?? `Frame ${i + 1}`}
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>
        )}

        <section className="mb-4">
          <h2 className="mb-1 text-sm font-semibold">Suspect trail</h2>
          <p className="text-xs">
            Not available. Cross-camera Re-ID sightings (FR-M04-02) are not yet collected, so no trail exists
            for this incident. That is an absence of data, not an absence of movement.
          </p>
        </section>

        <section className="mb-4">
          <h2 className="mb-1 text-sm font-semibold">Response timeline</h2>
          <table className="w-full text-xs">
            <tbody>
              {events.map((event) => (
                <tr key={event.event_id}>
                  <td className="w-32 align-top font-mono text-[10px]">
                    {new Date(event.ts).toLocaleString()}
                  </td>
                  <td className="align-top">
                    {event.event_type}
                    {event.prev_status && event.new_status
                      ? ` · ${event.prev_status} → ${event.new_status}`
                      : ""}
                    {event.actor_role ? ` · ${event.actor_role}` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {phases.length > 0 && (
            <table className="mt-2 w-full text-xs">
              <tbody>
                {phases.map((phase) => (
                  <tr key={phase.label}>
                    <td>{phase.label}</td>
                    <td className="text-right font-mono">{phase.human}</td>
                  </tr>
                ))}
                {total && (
                  <tr className="font-semibold">
                    <td>{total.label}</td>
                    <td className="text-right font-mono">{total.human}</td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </section>

        <footer className="border-t border-ink pt-2 text-[10px]">
          <p>
            Generated {new Date().toLocaleString()} · Evidence{" "}
            {evidence?.is_partial ? "partial: the buffer did not cover the whole window" : "complete"}
            {evidence?.original_expires_at
              ? ` · original retained until ${new Date(evidence.original_expires_at).toLocaleDateString()}`
              : ""}
          </p>
        </footer>
      </article>
    </>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <>
      <dt className="font-medium">{label}</dt>
      <dd>{value}</dd>
    </>
  );
}
