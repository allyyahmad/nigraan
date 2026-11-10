import { ArrowRight } from "lucide-react";
import { useState } from "react";

import { pakistanTime } from "@/app/time";
import { StateBlock, cx } from "@/design-system";
import type { Camera } from "@/types";

import { useTrailCandidatesQuery, useTrailQuery, type TrailStop } from "./api";

function clock(ts: string): string {
  return pakistanTime(new Date(ts)).slice(0, 8);
}

function duration(from: string, to: string): string {
  const seconds = Math.max(0, Math.round((new Date(to).getTime() - new Date(from).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return seconds % 60 ? `${minutes}m ${seconds % 60}s` : `${minutes}m`;
}

/** The cameras in visiting order, with repeats in a row collapsed. */
function route(stops: TrailStop[]): TrailStop[] {
  return stops.filter((stop, n) => n === 0 || stops[n - 1].camera_id !== stop.camera_id);
}

/**
 * The suspect's trail (F5, scene 1; FR-M04-04, -04a, -06): the people in frame
 * at the alert, the investigator choosing which one to follow (the system never
 * picks), then that person's route from camera to camera, with the time between
 * cameras and a picture to check each stop by. D68: a move to another camera is
 * claimed only on strong, repeated matches, and the tab says what it left out.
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
        Nobody was recorded around this incident, so there is no one to follow. People are recorded where the
        person detector finds them, about once every two seconds.
      </p>
    );
  }

  const stops = trail.data?.stops ?? [];
  const visited = route(stops);
  const moved = visited.length > 1;

  return (
    <div className="space-y-6">
      <fieldset>
        <legend className="text-body font-semibold">1. Choose who to follow</legend>
        <p className="text-label text-ink-muted">
          The people in frame when this alert was raised. The system does not decide who the suspect is.
        </p>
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
              <span className="block px-2 py-1">
                Person {n + 1} · {clock(p.ts)}
              </span>
            </button>
          ))}
        </div>
      </fieldset>

      {subject && !trail.data && <StateBlock state="loading" title="Working out where they went" />}
      {trail.data && (
        <section aria-labelledby="trail" className="space-y-4">
          <h3 id="trail" className="text-body font-semibold">
            2. Where they went
          </h3>

          <div className="rounded-soft bg-panel px-4 py-3 ring-1 ring-inset ring-line">
            <p className="text-body font-medium">
              {moved
                ? `Moved through ${visited.length} cameras`
                : `Only seen on ${name(visited[0]?.camera_id ?? "")}: no confirmed move to another camera`}
            </p>
            <ol aria-label="Route" className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-label">
              {visited.map((stop, n) => (
                <li key={`${stop.camera_id}-${stop.first_seen}`} className="flex items-center gap-2">
                  {n > 0 && <ArrowRight aria-hidden className="size-4 text-ink-muted" />}
                  <span className="font-medium">{name(stop.camera_id)}</span>
                  <span className="font-data tabular-nums text-ink-muted">{clock(stop.first_seen)}</span>
                </li>
              ))}
            </ol>
          </div>

          <ol aria-label="Stops on the route" className="space-y-2">
            {stops.map((stop, n) => (
              <li key={`${stop.camera_id}-${stop.first_seen}`}>
                {n > 0 && (
                  <p className="py-1 pl-3 text-caption text-ink-muted">
                    {duration(stops[n - 1].last_seen, stop.first_seen)} with no sighting
                    {stops[n - 1].camera_id !== stop.camera_id && `, then ${name(stop.camera_id)}`}
                  </p>
                )}
                <div
                  className={cx(
                    "flex gap-3 rounded-soft p-2 ring-1 ring-inset",
                    stop.has_subject ? "ring-focus" : "ring-line",
                  )}
                >
                  {stop.snapshot_url ? (
                    <img
                      src={stop.snapshot_url}
                      alt={`The match on ${name(stop.camera_id)}`}
                      className="aspect-[3/4] w-16 shrink-0 rounded-tight bg-video object-cover"
                    />
                  ) : (
                    <span aria-hidden className="aspect-[3/4] w-16 shrink-0 rounded-tight bg-video" />
                  )}
                  <div className="min-w-0 text-label">
                    <p className="font-medium">
                      {name(stop.camera_id)}
                      {stop.has_subject && <span className="text-ink-muted"> · the person you chose</span>}
                    </p>
                    <p className="font-data tabular-nums">
                      {clock(stop.first_seen)}
                      {stop.last_seen !== stop.first_seen &&
                        ` to ${clock(stop.last_seen)} (${duration(stop.first_seen, stop.last_seen)})`}
                    </p>
                    <p className="text-ink-muted">
                      Seen {stop.sightings} time{stop.sightings === 1 ? "" : "s"}
                      {stop.best_score != null && `, best match ${stop.best_score.toFixed(2)}`}
                    </p>
                  </div>
                </div>
              </li>
            ))}
          </ol>

          <section aria-labelledby="possible" className="space-y-2">
            <h3 id="possible" className="text-body font-semibold">
              3. Possibly seen on other cameras
            </h3>
            <p className="text-label text-ink-muted">
              Not confirmed. These look like the person you chose, and passed a second check by a stronger
              model. Compare the pictures yourself before acting on them.
            </p>
            {trail.data.possible.length === 0 ? (
              <p className="rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line">
                No likely look-alikes on other cameras
                {trail.data.possible_ruled_out > 0 &&
                  ` (${trail.data.possible_ruled_out} weaker one${trail.data.possible_ruled_out === 1 ? " was" : "s were"} ruled out by the second check)`}
                .
              </p>
            ) : (
              <ul aria-label="Possible sightings" className="grid gap-2 sm:grid-cols-2">
                {trail.data.possible.map((p) => (
                  <li
                    key={`${p.camera_id}-${p.first_seen}`}
                    className="flex gap-3 rounded-soft p-2 ring-1 ring-inset ring-line"
                  >
                    {p.snapshot_url ? (
                      <img
                        src={p.snapshot_url}
                        alt={`A possible match on ${name(p.camera_id)}`}
                        className="aspect-[3/4] w-16 shrink-0 rounded-tight bg-video object-cover"
                      />
                    ) : (
                      <span aria-hidden className="aspect-[3/4] w-16 shrink-0 rounded-tight bg-video" />
                    )}
                    <div className="min-w-0 text-label">
                      <p className="font-medium">{name(p.camera_id)}</p>
                      <p className="font-data tabular-nums">
                        {clock(p.first_seen)}
                        {p.last_seen !== p.first_seen && ` to ${clock(p.last_seen)}`}
                      </p>
                      <p className="text-ink-muted">
                        {p.check_score != null
                          ? `Second check ${p.check_score.toFixed(2)}, first ${p.quick_score.toFixed(2)}`
                          : `Match ${p.quick_score.toFixed(2)}, not re-checked`}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {trail.data.weak_links_hidden > 0 && (
            <p className="text-label text-ink-muted">
              {trail.data.weak_links_hidden} weaker look-alike match
              {trail.data.weak_links_hidden === 1 ? " was" : "es were"} left out: too weak to say this person
              was there.
            </p>
          )}

          <details className="rounded-soft bg-panel px-4 py-3 text-label ring-1 ring-inset ring-line">
            <summary className="cursor-pointer font-medium">How this works, and how far to trust it</summary>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-ink-muted">
              <li>
                About every two seconds, each person a camera sees is turned into an appearance fingerprint
                from their clothing and build. Heads are removed first, and faces are never used.
              </li>
              <li>
                The fingerprint of the person you chose is compared with everyone seen on every camera over
                the last {trail.data.window_minutes} minutes.
              </li>
              <li>
                A stop on the route, on this camera or another, must score at least{" "}
                {trail.data.cross_camera_threshold.toFixed(2)} more than once within half a minute. A move to
                another camera also cannot overlap the time they were still on this one.
              </li>
              <li>
                This matches appearance, not identity: two people dressed alike can match, and a person can be
                missed. Check each stop&apos;s picture yourself before relying on it.
              </li>
              <li>A gap means no camera recognised them then. It does not mean they stood still.</li>
              <li>
                &quot;Possibly seen&quot; lists look-alikes on other cameras that the live model could not
                confirm. Each is re-checked by a stronger model that is too slow to run on every person, and
                shown only if it scores at least {trail.data.verify_threshold.toFixed(2)}. On the test footage
                this kept 1 of 93 look-alikes on cameras that share no footage.
              </li>
            </ul>
          </details>
        </section>
      )}
    </div>
  );
}
