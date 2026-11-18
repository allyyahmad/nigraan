import { ArrowRight } from "lucide-react";
import { useState } from "react";

import { pakistanTime, useNow } from "@/app/time";
import { StateBlock, cx } from "@/design-system";
import type { Camera } from "@/types";

import { useTrailCandidatesQuery, useTrailQuery, useTrailSuggestedQuery, type TrailStop } from "./api";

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

/** How often an open trail is refreshed, so a sighting on another camera appears by itself. */
const TRAIL_REFRESH_MS = 15_000;

function ago(ts: string, now: number): string {
  const seconds = Math.max(0, Math.round((now - new Date(ts).getTime()) / 1000));
  if (seconds < 5) return "just now";
  if (seconds < 90) return `${seconds}s ago`;
  return `${Math.round(seconds / 60)} min ago`;
}

/**
 * Following a person of interest across cameras (F5, scene 1; FR-M04-04, -04a, -06).
 *
 * **The system picks who to follow, the operator corrects it.** Choosing a crop
 * and clicking cost time when seconds matter, so the people the model found in
 * contact with others at the alert are proposed (best first) and the first is
 * followed at once; the route then refreshes by itself while the tab is open. These
 * are persons of interest, not a finding of guilt: the model cannot tell an attacker
 * from the person being attacked, so any other person in frame can be followed
 * instead with one click. D68: a move to another camera is claimed only on strong,
 * repeated matches, and the tab says what it left out.
 */
export function TrailTab({ incidentId, cameras }: { incidentId: string; cameras: Camera[] }) {
  const candidates = useTrailCandidatesQuery(incidentId);
  const suggested = useTrailSuggestedQuery(incidentId);
  const [chosen, setChosen] = useState<string | null>(null);
  const now = useNow().getTime();
  const suggestedList = suggested.data ?? [];
  // The operator's pick wins; otherwise the system's first choice.
  const subject = chosen ?? suggestedList[0]?.sighting_id ?? null;
  const trail = useTrailQuery(
    { incidentId, subject: subject ?? "" },
    { skip: !subject, pollingInterval: TRAIL_REFRESH_MS },
  );
  const name = (id: string) => cameras.find((c) => c.camera_id === id)?.name ?? "A removed camera";

  if (candidates.isLoading || suggested.isLoading)
    return <StateBlock state="loading" title="Looking for who was in frame" />;
  const rank = new Map(suggestedList.map((s) => [s.sighting_id, s]));
  // The system's picks first, in its order; then everyone else in frame.
  const people = [...suggestedList, ...(candidates.data ?? []).filter((c) => !rank.has(c.sighting_id))];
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
  // The latest stop by time, and whether it is on a different camera from the alert's.
  const last = stops.length
    ? stops.reduce((a, b) => (new Date(b.last_seen) > new Date(a.last_seen) ? b : a))
    : null;
  const subjectStop = stops.find((s) => s.has_subject);
  const movedOn = !!last && !!subjectStop && last.camera_id !== subjectStop.camera_id;

  return (
    <div className="space-y-6">
      <fieldset>
        <legend className="text-body font-semibold">1. Who is being followed</legend>
        <p className="text-label text-ink-muted">
          {suggestedList.length > 0
            ? "Followed automatically: the people who were in contact with others when this alert was raised. They are persons of interest in the incident, not a finding of guilt, and the system cannot tell who started it. Choose someone else to follow them instead."
            : "Nobody stood out from the others, so choose who to follow."}
        </p>
        <div role="radiogroup" aria-label="Who to follow" className="mt-2 flex flex-wrap gap-2">
          {people.map((p, n) => {
            const pick = rank.get(p.sighting_id);
            return (
              <button
                key={p.sighting_id}
                type="button"
                role="radio"
                aria-checked={subject === p.sighting_id}
                onClick={() => setChosen(p.sighting_id)}
                title={pick?.reason}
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
                  {pick ? (
                    <span className="font-medium">
                      {pick.rank === 1 ? "Following" : `Also involved ${pick.rank}`}
                    </span>
                  ) : (
                    <span>Person {n + 1}</span>
                  )}{" "}
                  · {clock(p.ts)}
                </span>
              </button>
            );
          })}
        </div>
      </fieldset>

      {subject && !trail.data && <StateBlock state="loading" title="Working out where they went" />}
      {trail.data && (
        <section aria-labelledby="trail" className="space-y-4">
          <h3 id="trail" className="text-body font-semibold">
            2. Where they went
          </h3>

          {last && (
            <div
              role="status"
              className={cx(
                "rounded-soft px-4 py-3 ring-2 ring-inset",
                movedOn ? "bg-panel ring-focus" : "bg-panel ring-line",
              )}
            >
              <p className="text-label text-ink-muted">Last known location</p>
              <p className="text-body font-semibold">
                {name(last.camera_id)}
                <span className="font-data font-normal tabular-nums text-ink-muted">
                  {" "}
                  · {clock(last.last_seen)} · {ago(last.last_seen, now)}
                </span>
              </p>
              <p className="text-label text-ink-muted">
                {movedOn
                  ? "Moved to another camera since the alert. This updates by itself."
                  : "Still on the camera that raised the alert. This updates by itself."}
              </p>
            </div>
          )}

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
                      {stop.has_subject && (
                        <span className="text-ink-muted"> · the person being followed</span>
                      )}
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
              Not confirmed. These look like the person being followed, and passed a second check by a
              stronger model. Compare the pictures yourself before acting on them.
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
                The fingerprint of the person being followed is compared with everyone seen on every camera
                over the last {trail.data.window_minutes} minutes.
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
