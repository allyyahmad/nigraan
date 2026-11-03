import { useState } from "react";

import { pakistanTime } from "@/app/time";
import { StateBlock, cx } from "@/design-system";
import type { Camera } from "@/types";

import { useTrailCandidatesQuery, useTrailQuery } from "./api";

/**
 * The suspect's trail (F5, scene 1; FR-M04-04, -04a, -06): the people the
 * camera saw around the incident, the investigator choosing which one to
 * follow (the system never picks), then that person's sightings across the
 * estate, each with its match score shown, and the gaps where no camera saw
 * them marked as gaps, not as standing still.
 *
 * Empty where re-identification recorded nobody around the incident (or no
 * model is installed, O-25), and the tab says so rather than hiding.
 */
export function TrailTab({ incidentId, cameras }: { incidentId: string; cameras: Camera[] }) {
  const candidates = useTrailCandidatesQuery(incidentId);
  const [subject, setSubject] = useState<string | null>(null);
  const trail = useTrailQuery({ incidentId, subject: subject ?? "" }, { skip: !subject });
  const name = (id: string) => cameras.find((c) => c.camera_id === id)?.name ?? "A removed camera";

  if (candidates.isLoading) return <StateBlock state="loading" title="Looking for who was in frame" />;
  const people = candidates.data ?? [];
  if (people.length === 0) {
    return (
      <p className="rounded-soft bg-panel px-4 py-3 text-body text-ink-muted ring-1 ring-inset ring-line">
        No one was recorded around this incident. People are recorded where the person detector found them,
        about once every two seconds each, when the re-identification model is installed; a trail can be
        followed from any of them.
      </p>
    );
  }

  return (
    <div className="space-y-5">
      <fieldset>
        <legend className="text-body font-semibold">Who to follow</legend>
        <p className="text-label text-ink-muted">Everyone the camera saw around the incident. Choose one.</p>
        <div role="radiogroup" aria-label="Who to follow" className="mt-2 flex flex-wrap gap-2">
          {people.map((p, n) => (
            <button
              key={p.sighting_id}
              type="button"
              role="radio"
              aria-checked={subject === p.sighting_id}
              onClick={() => setSubject(p.sighting_id)}
              className={cx(
                "w-28 overflow-hidden rounded-soft text-left text-caption ring-2 ring-inset",
                subject === p.sighting_id ? "ring-focus" : "ring-line",
              )}
            >
              {p.snapshot_url ? (
                <img
                  src={p.snapshot_url}
                  alt={`Person ${n + 1}`}
                  className="aspect-[3/4] w-full bg-video object-cover"
                />
              ) : (
                <span className="grid aspect-[3/4] place-items-center bg-video text-on-video/80">
                  Person {n + 1}
                </span>
              )}
              <span className="block px-2 py-1">{pakistanTime(new Date(p.ts))}</span>
            </button>
          ))}
        </div>
      </fieldset>

      {subject && !trail.data && <StateBlock state="loading" title="Drawing the trail" />}
      {trail.data && (
        <section aria-labelledby="trail" className="space-y-2">
          <h3 id="trail" className="text-body font-semibold">
            Their movements
          </h3>
          <p className="text-body">{trail.data.summary}</p>
          <p className="text-caption text-ink-muted">
            Each link cleared a match score of {trail.data.threshold.toFixed(2)}, over{" "}
            {trail.data.window_minutes} minutes.
          </p>
          <ol className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
            {trail.data.points.map((point) => (
              <li
                key={point.sighting_id}
                className="flex items-center justify-between gap-4 px-3 py-2 text-label"
              >
                <span className="font-data tabular-nums">{pakistanTime(new Date(point.ts))}</span>
                <span className="flex-1">{name(point.camera_id)}</span>
                <span className="font-data tabular-nums text-ink-muted">
                  {point.is_subject ? "the person chosen" : `match ${point.score.toFixed(2)}`}
                </span>
              </li>
            ))}
          </ol>
          {trail.data.blind_spots.length > 0 && (
            <ul aria-label="Blind spots" className="space-y-1">
              {trail.data.blind_spots.map((gap) => (
                <li key={String(gap.after)} className="text-label text-sev-high">
                  No camera saw them from {pakistanTime(new Date(String(gap.after)))} to{" "}
                  {pakistanTime(new Date(String(gap.before)))}: we were not watching, not that they stood
                  still.
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
